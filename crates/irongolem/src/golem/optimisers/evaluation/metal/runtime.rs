use std::time::Instant;

use metal_rs::{
    foreign_types::ForeignType,
    objc::{rc::autoreleasepool, runtime::Sel, Message},
    Buffer, CommandQueue, CompileOptions, ComputePipelineState, Device, MTLBuffer,
    MTLCommandBufferStatus, MTLResourceOptions, MTLSize,
};
use serde::Serialize;

use super::{
    compile, required_bytes, MultiObjectiveBatch, MultiObjectiveResult, RegressionData, LANES,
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

/// A missing device can mean the host has denied this process GPU access.
pub fn devices() -> Vec<MetalDevice> {
    autoreleasepool(|| Device::all().iter().map(describe).collect())
}

/// GPU time is contained within submit_wait_ns. It must not be added twice.
#[derive(Clone, Copy, Debug, Serialize)]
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
}

/// Synchronous Metal regression. The cap covers all explicit GPU data buffers.
/// The driver, compiled pipeline and host memory are outside that budget.
pub struct MetalEvaluator {
    device: Device,
    queue: CommandQueue,
    pipeline: ComputePipelineState,
    byte_limit: u64,
    stats: Option<DispatchStats>,
}

// A heap estimate can omit the page padding of a standalone shared buffer.
pub(super) fn page_budget(limit: u64, page: u64) -> u64 {
    limit - limit % page
}

impl MetalEvaluator {
    pub fn new(registry_id: u64, byte_limit: u64) -> Result<Self, String> {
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
            let library =
                device.new_library_with_source(include_str!("regression.metal"), &options)?;
            let function = library.get_function("regression", None)?;
            let pipeline = device.new_compute_pipeline_state_with_function(&function)?;
            if pipeline.max_total_threads_per_threadgroup() < LANES as u64 {
                return Err("Device cannot run a 256-thread reduction".into());
            }
            let queue = device.new_command_queue();
            Ok(Self {
                device,
                queue,
                pipeline,
                byte_limit,
                stats: None,
            })
        })
    }

    pub fn device(&self) -> MetalDevice {
        autoreleasepool(|| describe(&self.device))
    }

    pub fn last_dispatch(&self) -> Option<DispatchStats> {
        self.stats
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
        autoreleasepool(|| self.dispatch(data, batch))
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

    fn dispatch(
        &mut self,
        data: &RegressionData,
        batch: MultiObjectiveBatch<'_>,
    ) -> Result<Vec<MultiObjectiveResult>, String> {
        let clock = Instant::now();
        let ns = || clock.elapsed().as_nanos() as u64;
        let graphs = compile(&batch)?;
        let count = graphs.ids.len();
        let n = data.samples.len();
        let bytes = required_bytes(count, graphs.nodes.len(), n)?;
        let output_bytes = count as u64 * 8;
        let input_bytes = bytes - output_bytes;
        let pack_ns = ns();
        let buffer = self.allocate(bytes)?;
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
            pairs.copy_from_nonoverlapping(data.samples.as_ptr(), n);
        }
        let uploaded = ns();
        let command = self.queue.new_command_buffer();
        let encoder = command.new_compute_command_encoder();
        encoder.set_compute_pipeline_state(&self.pipeline);
        encoder.set_buffer(0, Some(&buffer), 0);
        encoder.dispatch_thread_groups(
            MTLSize::new(count as u64, 1, 1),
            MTLSize::new(LANES as u64, 1, 1),
        );
        encoder.end_encoding();
        command.commit();
        command.wait_until_completed();
        if command.status() != MTLCommandBufferStatus::Completed {
            return Err(format!(
                "Metal dispatch failed with status {:?}",
                command.status()
            ));
        }
        let completed = ns();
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
        // SAFETY: one completed threadgroup wrote exactly two f32 values for
        // each graph. The shared buffer remains alive for the entire read.
        let outputs = unsafe {
            std::slice::from_raw_parts(ptr.add(input_bytes as usize / 4).cast::<f32>(), count * 2)
        };
        let scores: Vec<_> = outputs.iter().copied().map(f64::from).collect();
        let mut rows = batch.unpack(&graphs.ids, &scores)?;
        for row in &mut rows {
            if row
                .fitness
                .as_ref()
                .is_ok_and(|values| !values[0].is_finite())
            {
                row.fitness = Err("Non-finite regression loss".into());
            }
        }
        self.stats = Some(DispatchStats {
            allocated_bytes,
            input_bytes,
            output_bytes,
            pack_ns,
            allocation_ns: allocated - pack_ns,
            upload_ns: uploaded - allocated,
            submit_wait_ns: completed - uploaded,
            gpu_ns: ((end - start) * 1e9).round() as u64,
            readback_ns: ns() - completed,
        });
        Ok(rows)
    }
}
