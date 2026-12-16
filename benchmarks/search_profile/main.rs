#[cfg(target_os = "macos")]
mod apple;

#[cfg(target_os = "macos")]
fn main() -> Result<(), String> {
    apple::run()
}

#[cfg(not(target_os = "macos"))]
fn main() -> Result<(), String> {
    Err("Search profiling requires macOS and Metal".into())
}
