use std::io::{BufRead, BufReader, Read, Write};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{self, Receiver, Sender};
use std::thread::{self, JoinHandle};
use std::time::Duration;

use serde_json::Value;

use crate::timed::Deadline;

const MAX_FRAME: usize = 1 << 20;
pub const STARTUP_DEADLINE: Duration = Duration::from_secs(120);
pub const REQUEST_DEADLINE: Duration = Duration::from_secs(30);

pub struct Worker {
    child: Child,
    commands: Option<Sender<Vec<u8>>>,
    replies: Receiver<Result<Value, String>>,
    io: Option<JoinHandle<()>>,
    next_request: u64,
    cutoff: Option<Deadline>,
}

impl Worker {
    pub fn launch(
        command: &mut Command,
        wait: Duration,
        cutoff: Option<Deadline>,
    ) -> Result<(Self, Value), String> {
        if let Some(cutoff) = cutoff {
            cutoff.clamp(wait)?;
        }
        let mut child = command
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .spawn()
            .map_err(|error| format!("Could not start FEDOT worker: {error}"))?;
        let mut input = child.stdin.take().expect("piped stdin");
        let mut output = BufReader::new(child.stdout.take().expect("piped stdout"));
        let (command_tx, command_rx) = mpsc::channel::<Vec<u8>>();
        let (reply_tx, reply_rx) = mpsc::channel();
        let io = thread::spawn(move || loop {
            let frame = read_frame(&mut output);
            let failed = frame.is_err();
            if reply_tx.send(frame).is_err() || failed {
                break;
            }
            let Ok(request) = command_rx.recv() else {
                break;
            };
            if let Err(error) = input.write_all(&request) {
                let _ = reply_tx.send(Err(format!("FEDOT worker pipe write failed: {error}")));
                break;
            }
        });
        let worker = Self {
            child,
            commands: Some(command_tx),
            replies: reply_rx,
            io: Some(io),
            next_request: 0,
            cutoff,
        };
        let ready = worker.receive(wait, "ready")?;
        if ready["version"].as_u64() != Some(1) || !ready["manifest"].is_object() {
            return Err("Invalid FEDOT worker ready message".into());
        }
        Ok((worker, ready["manifest"].clone()))
    }

    pub fn exchange(
        &mut self,
        mut request: Value,
        reply_kind: &str,
        wait: Duration,
    ) -> Result<Value, String> {
        let request_id = self.next_request;
        request["request_id"] = request_id.into();
        let mut frame = serde_json::to_vec(&request).map_err(|error| error.to_string())?;
        frame.push(b'\n');
        if frame.len() > MAX_FRAME {
            return Err("Request exceeded the frame size limit".into());
        }
        if let Some(cutoff) = self.cutoff {
            cutoff.clamp(wait)?;
        }
        self.commands
            .as_ref()
            .expect("live worker")
            .send(frame)
            .map_err(|_| "FEDOT worker closed its request pipe")?;
        let reply = self.receive(wait, reply_kind)?;
        if reply["request_id"].as_u64() != Some(request_id) {
            return Err("FEDOT worker returned a mismatched request ID".into());
        }
        self.next_request += 1;
        Ok(reply)
    }

    fn receive(&self, wait: Duration, kind: &str) -> Result<Value, String> {
        let wait = self.cutoff.map_or(Ok(wait), |cutoff| cutoff.clamp(wait))?;
        let reply = self
            .replies
            .recv_timeout(wait)
            .map_err(|error| format!("Waiting for FEDOT worker {kind}: {error}"))??;
        match reply["kind"].as_str() {
            Some(reply_kind) if reply_kind == kind => Ok(reply),
            Some("error") => Err(format!("FEDOT worker: {}", reply["message"])),
            _ => Err(format!("Expected FEDOT worker {kind} message")),
        }
    }
}

impl Drop for Worker {
    fn drop(&mut self) {
        self.commands.take();
        let _ = self.child.kill();
        let _ = self.child.wait();
        if let Some(io) = self.io.take() {
            let _ = io.join();
        }
    }
}

fn read_frame(reader: &mut impl BufRead) -> Result<Value, String> {
    let mut buffer = Vec::new();
    reader
        .take((MAX_FRAME + 1) as u64)
        .read_until(b'\n', &mut buffer)
        .map_err(|error| format!("FEDOT worker pipe read failed: {error}"))?;
    if buffer.is_empty() {
        return Err("FEDOT worker closed its reply pipe".into());
    }
    if buffer.len() > MAX_FRAME || !buffer.ends_with(b"\n") {
        return Err("Invalid FEDOT reply frame size or termination".into());
    }
    serde_json::from_slice::<Value>(&buffer)
        .map_err(|error| format!("Malformed FEDOT worker JSON: {error}"))
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    const READY: &str = r#"printf '%s\n' '{"kind":"ready","version":1,"manifest":{}}'"#;

    #[test]
    fn response_deadline_covers_a_blocked_write_and_child_is_reaped() {
        let mut command = Command::new("/bin/sh");
        command.args(["-c", &format!("{READY}; exec sleep 60")]);
        let (mut worker, _) = Worker::launch(&mut command, Duration::from_secs(2), None).unwrap();
        let pid = worker.child.id();
        let error = worker
            .exchange(
                json!({"kind": "evaluate", "oversized_pipe_write": "x".repeat(MAX_FRAME / 2)}),
                "evaluated",
                Duration::from_millis(100),
            )
            .unwrap_err();
        assert!(error.contains("timed out"), "{error}");
        drop(worker);
        let status = Command::new("/bin/sh")
            .args(["-c", &format!("kill -0 {pid} 2>/dev/null")])
            .status()
            .unwrap();
        assert!(!status.success());
    }

    #[test]
    fn closed_pipe_is_reported() {
        let mut command = Command::new("/bin/sh");
        command.args(["-c", &format!("{READY}; read line")]);
        let (mut worker, _) = Worker::launch(&mut command, Duration::from_secs(2), None).unwrap();
        let error = worker
            .exchange(
                json!({"kind": "evaluate"}),
                "evaluated",
                Duration::from_secs(2),
            )
            .unwrap_err();
        assert!(error.contains("closed its reply pipe"), "{error}");
    }

    #[test]
    fn rejects_wrong_envelope_and_request_id() {
        for (frame, expected) in [
            ("this isn't json", "Malformed FEDOT worker JSON"),
            (
                r#"{"kind":"something_else","request_id":0}"#,
                "Expected FEDOT worker evaluated",
            ),
            (
                r#"{"kind":"evaluated","request_id":1}"#,
                "mismatched request ID",
            ),
        ] {
            let script = format!("{READY}; read line; printf '%s\\n' \"$1\"");
            let mut command = Command::new("/bin/sh");
            command.args(["-c", &script, "fake-worker", frame]);
            let (mut worker, _) =
                Worker::launch(&mut command, Duration::from_secs(2), None).unwrap();
            let error = worker
                .exchange(
                    json!({"kind": "evaluate"}),
                    "evaluated",
                    Duration::from_secs(2),
                )
                .unwrap_err();
            assert!(error.contains(expected), "{error}");
        }
    }

    #[test]
    fn rejects_oversized_and_unterminated_frames() {
        assert!(read_frame(&mut &b"{}"[..]).is_err());
        let mut oversized = vec![b' '; MAX_FRAME];
        oversized.push(b'\n');
        assert!(read_frame(&mut oversized.as_slice()).is_err());
    }
}
