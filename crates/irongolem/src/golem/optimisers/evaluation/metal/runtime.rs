use std::time::Instant;

use metal_rs::{
    foreign_types::ForeignType,
    objc::{rc::autoreleasepool, runtime::Sel, Message},
    Buffer, CommandBuffer, CommandQueue, CompileOptions, ComputePipelineState, Device, MTLBuffer,
    MTLCommandBufferStatus, MTLResourceOptions, MTLSize,
};
use serde::Serialize;

use super::{
    compact, compile, layout_bytes, required_bytes, MultiObjectiveBatch, MultiObjectiveResult,
    Programs, RegressionData, LANES,
};

#[derive(Debug, Serialize)]
pub struct MetalDevice {
    pub registry_id: u64,
    pub name: String,
    pub unified_memory: bool,
    pub max_buffer_bytes: u64,
}

fn describe(device: &Device) -> MetalDevice {
    MetalDevice {
        registry_id: device.registry_id(),
        name: device.name().to_owned(),
        unified_memory: device.has_unified_memory(),
        max_buffer_bytes: device.max_buffer_length(),
    }
}

mod pipeline;
pub use pipeline::{MetalPipeline, PipelineStats};

fn scores(ids: impl ExactSizeIterator<Item = usize>, outputs: &[f32]) -> Vec<MultiObjectiveResult> {
    ids.zip(outputs.chunks_exact(2))
        .map(|(id, pair)| MultiObjectiveResult {
            id,
            fitness: if pair[0].is_finite() {
                Ok(vec![f64::from(pair[0]), f64::from(pair[1])])
            } else {
                Err("Non-finite regression loss".into())
            },
        })
        .collect()
}

// Host uptime in nanoseconds, in the time domain used by the command timestamps.
fn uptime_ns() -> u64 {
    unsafe extern "C" {
        fn clock_gettime_nsec_np(clock: std::ffi::c_int) -> u64;
    }
    // SAFETY: CLOCK_UPTIME_RAW is 8 in the macOS SDK.
    unsafe { clock_gettime_nsec_np(8) }
}

/// A missing device can mean the host has denied this process GPU access.
pub fn devices() -> Vec<MetalDevice> {
    autoreleasepool(|| Device::all().iter().map(describe).collect())
}

/// GPU time is contained within submit_wait_ns. It must not be added twice.
#[derive(Clone, Copy, Debug, Default, Serialize)]
pub struct DispatchStats {
    pub allocated_bytes: u64,
    pub input_bytes: u64,
    pub output_bytes: u64,
    pub pack_ns: u64,
    pub allocation_ns: u64,
    pub upload_ns: u64,
    pub submit_wait_ns: u64,
    pub gpu_ns: u64,
    pub readback_ns: u64,
    pub scratch_bytes: u64,
    pub tiles: usize,
    pub buffer_reuses: usize,
}

/// Synchronous Metal regression. The cap covers all explicit GPU data buffers.
/// The driver, compiled pipeline and host memory are outside that budget.
pub struct MetalEvaluator {
    device: Device,
    queue: CommandQueue,
    pipeline: ComputePipelineState,
    groups: Option<usize>,
    merge: Option<ComputePipelineState>,
    buffer: Option<Buffer>,
    byte_limit: u64,
    stats: Option<DispatchStats>,
}

// A heap estimate can omit the page padding of a standalone shared buffer.
pub(super) fn page_budget(limit: u64, page: u64) -> u64 {
    limit - limit % page
}

impl MetalEvaluator {
    pub fn new(registry_id: u64, byte_limit: u64) -> Result<Self, String> {
        Self::build(registry_id, byte_limit, None)
    }

    /// Vectorized Metal kernel. Select 1, 4, 16 or 64 threadgroups per graph.
    /// The buffer is retained until this evaluator grows or is dropped.
    pub fn optimized(registry_id: u64, byte_limit: u64, groups: usize) -> Result<Self, String> {
        layout_bytes(0, 0, 0, groups)?;
        Self::build(registry_id, byte_limit, Some(groups))
    }

    fn build(registry_id: u64, byte_limit: u64, groups: Option<usize>) -> Result<Self, String> {
        if byte_limit == 0 {
            return Err("Metal byte limit must be positive".into());
        }
        unsafe extern "C" {
            fn getpagesize() -> std::ffi::c_int;
        }
        // SAFETY: macOS getpagesize takes no arguments and returns a positive int.
        let page = unsafe { getpagesize() };
        if page <= 0 {
            return Err("Cannot determine the shared memory page size".into());
        }
        let byte_limit = page_budget(byte_limit, page as u64);
        autoreleasepool(|| {
            let device = Device::all()
                .into_iter()
                .find(|d| d.registry_id() == registry_id)
                .ok_or_else(|| format!("Metal device {registry_id} unavailable"))?;
            let options = CompileOptions::new();
            options.set_fast_math_enabled(false);
            let source = match groups {
                None => include_str!("regression.metal").to_owned(),
                Some(n) => format!("#define GROUPS {n}\n{}", include_str!("vector.metal")),
            };
            let library = device.new_library_with_source(&source, &options)?;
            let make_pipeline = |name| -> Result<_, String> {
                let function = library.get_function(name, None)?;
                let pipeline = device.new_compute_pipeline_state_with_function(&function)?;
                let threads = if groups.is_some() { 64 } else { LANES as u64 };
                if pipeline.max_total_threads_per_threadgroup() < threads {
                    return Err(format!("Device cannot run a {threads}-thread reduction"));
                }
                Ok(pipeline)
            };
            let pipeline = make_pipeline("regression")?;
            let merge = if groups.unwrap_or(1) > 1 {
                Some(make_pipeline("merge_losses")?)
            } else {
                None
            };
            let queue = device.new_command_queue();
            Ok(Self {
                device,
                queue,
                pipeline,
                groups,
                merge,
                buffer: None,
                byte_limit,
                stats: None,
            })
        })
    }

    pub fn device(&self) -> MetalDevice {
        autoreleasepool(|| describe(&self.device))
    }

    /// Free the reusable data buffer without rebuilding the Metal pipeline.
    pub fn release_buffer(&mut self) {
        self.buffer = None;
    }

    pub fn last_dispatch(&self) -> Option<DispatchStats> {
        self.stats
    }

    /// Consume borrowed input/target blocks without materializing a full dataset.
    /// Weight the GPU means by tile length in f64. Stats report peak allocation
    /// and scratch space, plus total transfers and dispatch time across tiles.
    pub fn evaluate_streaming<'s>(
        &mut self,
        blocks: impl IntoIterator<Item = &'s [[f32; 2]]>,
        batch: MultiObjectiveBatch<'_>,
    ) -> Result<Vec<MultiObjectiveResult>, String> {
        self.stats = None;
        if batch.requests.is_empty() {
            return Ok(Vec::new());
        }
        let start = Instant::now();
        let graphs = compact(&batch)?;
        let fixed = layout_bytes(
            batch.requests.len(),
            graphs.nodes.len(),
            0,
            self.groups.unwrap_or(1),
        )?;
        let cap = self
            .byte_limit
            .min(self.device.max_buffer_length())
            .min(u32::MAX as u64 * 4);
        let tile_size = (cap.saturating_sub(fixed) / 8) as usize;
        if tile_size == 0 {
            return Err("Metal memory limit cannot fit the graphs and one sample".into());
        }
        let mut stats = DispatchStats {
            pack_ns: start.elapsed().as_nanos() as u64,
            ..Default::default()
        };
        let mut total = 0usize;
        let mut sums = vec![0f64; batch.requests.len()];
        for block in blocks {
            for samples in block.chunks(tile_size) {
                if samples.iter().flatten().any(|v| !v.is_finite()) {
                    return Err("Expected finite input and target pairs".into());
                }
                total = total.checked_add(samples.len()).ok_or("Too many samples")?;
                let ((), tile) = autoreleasepool(|| {
                    self.dispatch(samples, &graphs, 0, |outputs| {
                        for (sum, pair) in sums.iter_mut().zip(outputs.chunks_exact(2)) {
                            *sum += f64::from(pair[0]) * samples.len() as f64;
                        }
                    })
                })?;
                stats.tiles += 1;
                stats.buffer_reuses += tile.buffer_reuses;
                stats.allocated_bytes = stats.allocated_bytes.max(tile.allocated_bytes);
                stats.scratch_bytes = tile.scratch_bytes;
                stats.input_bytes += tile.input_bytes;
                stats.output_bytes += tile.output_bytes;
                stats.allocation_ns += tile.allocation_ns;
                stats.upload_ns += tile.upload_ns;
                stats.submit_wait_ns += tile.submit_wait_ns;
                stats.gpu_ns += tile.gpu_ns;
                stats.readback_ns += tile.readback_ns;
            }
        }
        if total == 0 {
            return Err("Expected nonempty input and target pairs".into());
        }
        self.stats = Some(stats);
        Ok(batch
            .requests
            .iter()
            .zip(sums)
            .map(|(r, sum)| MultiObjectiveResult {
                id: r.id,
                fitness: if sum.is_finite() {
                    Ok(vec![sum / total as f64, r.graph.nodes.len() as f64])
                } else {
                    Err("Non-finite regression loss".into())
                },
            })
            .collect())
    }

    /// The caller can plug this method into MultiObjectiveEvaluator::external.
    pub fn evaluate(
        &mut self,
        data: &RegressionData,
        batch: MultiObjectiveBatch<'_>,
    ) -> Result<Vec<MultiObjectiveResult>, String> {
        self.stats = None;
        if batch.requests.is_empty() {
            return Ok(Vec::new());
        }
        let clock = Instant::now();
        let programs = if self.groups.is_some() {
            compact(&batch)?
        } else {
            let packed = compile(&batch)?;
            Programs {
                nodes: packed.nodes,
                node_offsets: packed.node_offsets,
            }
        };
        let pack_ns = clock.elapsed().as_nanos() as u64;
        let (rows, stats) = autoreleasepool(|| {
            self.dispatch(&data.samples, &programs, pack_ns, |outputs| {
                scores(batch.requests.iter().map(|r| r.id), outputs)
            })
        })?;
        self.stats = Some(stats);
        Ok(rows)
    }

    fn allocate(&self, bytes: u64) -> Result<Buffer, String> {
        let options = MTLResourceOptions::StorageModeShared;
        let cap = self.byte_limit.min(self.device.max_buffer_length());
        if bytes > cap || self.device.heap_buffer_size_and_align(bytes, options).size > cap {
            return Err(format!("Metal memory limit of {cap} bytes exceeded by batch ({bytes} bytes before alignment)"));
        }
        // The binding's new_buffer assumes a non-null result. Metal allows nil
        // on allocation failure, so check the retained return value ourselves.
        let ptr: *mut MTLBuffer = unsafe {
            self.device
                .send_message(
                    Sel::register("newBufferWithLength:options:"),
                    (bytes, options.bits()),
                )
                .map_err(|e| e.to_string())?
        };
        if ptr.is_null() {
            return Err(format!("Could not allocate {bytes} Metal bytes"));
        }
        // SAFETY: newBuffer returns one owned +1 reference of this concrete type.
        let buffer = unsafe { Buffer::from_ptr(ptr) };
        if buffer.allocated_size() > cap || buffer.length() < bytes || buffer.contents().is_null() {
            return Err("Metal buffer is inaccessible or exceeds the memory limit".into());
        }
        Ok(buffer)
    }

    fn dispatch<R>(
        &mut self,
        samples: &[[f32; 2]],
        graphs: &Programs,
        pack_ns: u64,
        read: impl FnOnce(&[f32]) -> R,
    ) -> Result<(R, DispatchStats), String> {
        let reusable = self.buffer.take();
        let flight = self.enqueue(samples, graphs, pack_ns, reusable)?;
        let (rows, completed) = flight.finish(read)?;
        if self.groups.is_some() {
            self.buffer = Some(completed.buffer);
        }
        Ok((rows, completed.stats))
    }

    fn enqueue(
        &self,
        samples: &[[f32; 2]],
        graphs: &Programs,
        pack_ns: u64,
        reusable: Option<Buffer>,
    ) -> Result<InFlight, String> {
        let clock = Instant::now();
        let ns = || clock.elapsed().as_nanos() as u64;
        let count = graphs.node_offsets.len() - 1;
        let n = samples.len();
        let groups = self.groups.unwrap_or(1);
        let bytes = layout_bytes(count, graphs.nodes.len(), n, groups)?;
        let scratch_bytes = bytes - required_bytes(count, graphs.nodes.len(), n)?;
        let output_bytes = count as u64 * 8;
        let input_bytes = bytes - output_bytes - scratch_bytes;
        // Drop an undersized buffer before allocating its replacement.
        let prior = reusable.filter(|buffer| buffer.length() >= bytes);
        let buffer_reuses = usize::from(prior.is_some());
        let buffer = match prior {
            Some(b) => b,
            None => self.allocate(bytes)?,
        };
        let allocated_bytes = buffer.allocated_size();
        let allocated = ns();
        let ptr = buffer.contents().cast::<u32>();
        // SAFETY: the single checked buffer has room for the header, offsets,
        // ops, pairs and outputs. It cannot overlap any of the source arrays.
        unsafe {
            ptr.write(n as u32);
            ptr.add(1).write(count as u32);
            let offsets = ptr.add(2);
            offsets.copy_from_nonoverlapping(graphs.node_offsets.as_ptr(), count + 1);
            let ops = offsets.add(count + 1);
            ops.copy_from_nonoverlapping(graphs.nodes.as_ptr(), graphs.nodes.len());
            let pairs = ops.add(graphs.nodes.len()).cast::<[f32; 2]>();
            pairs.copy_from_nonoverlapping(samples.as_ptr(), n);
        }
        let uploaded = ns();
        let prep_end_ns = uptime_ns();
        let command = self.queue.new_command_buffer();
        let encoder = command.new_compute_command_encoder();
        encoder.set_compute_pipeline_state(&self.pipeline);
        encoder.set_buffer(0, Some(&buffer), 0);
        let threads = if self.groups.is_some() {
            64
        } else {
            LANES as u64
        };
        encoder.dispatch_thread_groups(
            MTLSize::new(count as u64, groups as u64, 1),
            MTLSize::new(threads, 1, 1),
        );
        encoder.end_encoding();
        if let Some(merge) = &self.merge {
            // Separate tracked encoders serialize partial writes and reduction.
            let encoder = command.new_compute_command_encoder();
            encoder.set_compute_pipeline_state(merge);
            encoder.set_buffer(0, Some(&buffer), 0);
            encoder
                .dispatch_thread_groups(MTLSize::new(count as u64, 1, 1), MTLSize::new(64, 1, 1));
            encoder.end_encoding();
        }
        let command = command.to_owned();
        command.commit();
        Ok(InFlight {
            command,
            buffer,
            clock,
            prep_end_ns,
            stats: DispatchStats {
                allocated_bytes,
                input_bytes,
                output_bytes,
                pack_ns,
                allocation_ns: allocated,
                upload_ns: uploaded - allocated,
                scratch_bytes,
                tiles: 1,
                buffer_reuses,
                ..Default::default()
            },
        })
    }
}

// A retained command survives the submitter's autorelease pool. Its private
// buffer is unavailable for reuse until the command has completed.
struct InFlight {
    command: CommandBuffer,
    buffer: Buffer,
    clock: Instant,
    prep_end_ns: u64,
    stats: DispatchStats,
}

struct Completed {
    buffer: Buffer,
    stats: DispatchStats,
    gpu_start_ns: u64,
    gpu_end_ns: u64,
}

impl InFlight {
    fn finish<R>(self, read: impl FnOnce(&[f32]) -> R) -> Result<(R, Completed), String> {
        let Self {
            command,
            buffer,
            clock,
            mut stats,
            ..
        } = self;
        command.wait_until_completed();
        if command.status() != MTLCommandBufferStatus::Completed {
            return Err(format!(
                "Metal dispatch failed with status {:?}",
                command.status()
            ));
        }
        let completed = clock.elapsed().as_nanos() as u64;
        // SAFETY: both MTLCommandBuffer timestamp properties return CFTimeInterval (f64).
        let (start, end): (f64, f64) = unsafe {
            (
                command
                    .send_message(Sel::register("GPUStartTime"), ())
                    .map_err(|e| e.to_string())?,
                command
                    .send_message(Sel::register("GPUEndTime"), ())
                    .map_err(|e| e.to_string())?,
            )
        };
        let count = stats.output_bytes as usize / 4;
        let ptr = buffer.contents().cast::<f32>();
        // SAFETY: only the completed command writes the checked output region.
        // The owning buffer lives until the caller finishes reading the slice.
        let outputs =
            unsafe { std::slice::from_raw_parts(ptr.add(stats.input_bytes as usize / 4), count) };
        let rows = read(outputs);
        stats.submit_wait_ns = completed - stats.allocation_ns - stats.upload_ns;
        stats.gpu_ns = ((end - start) * 1e9).round() as u64;
        stats.readback_ns = clock.elapsed().as_nanos() as u64 - completed;
        Ok((
            rows,
            Completed {
                buffer,
                stats,
                gpu_start_ns: (start * 1e9).round() as u64,
                gpu_end_ns: (end * 1e9).round() as u64,
            },
        ))
    }
}
