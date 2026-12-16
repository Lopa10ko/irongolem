//! Diagnostic only. Copied into a temporary crate by diagnose.py.
//! A trailing byte identifies the allocation site even on a different drop thread.
use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};

const SITES: [&str; 8] = [
    "outside", "index", "exchange", "nodes", "links", "history", "restore", "initial",
];
thread_local! { static SITE: Cell<u8> = const { Cell::new(0) }; }

pub struct Scope(u8);
pub fn enter(id: u8) -> Scope {
    assert!((id as usize) < SITES.len());
    Scope(SITE.replace(id))
}
impl Drop for Scope {
    fn drop(&mut self) {
        SITE.set(self.0);
    }
}

struct Counts {
    bins: [AtomicUsize; 4],
    bytes: AtomicUsize,
    live: AtomicUsize,
    peak: AtomicUsize,
}
static COUNTS: [Counts; SITES.len()] = [const {
    Counts {
        bins: [const { AtomicUsize::new(0) }; 4],
        bytes: AtomicUsize::new(0),
        live: AtomicUsize::new(0),
        peak: AtomicUsize::new(0),
    }
}; SITES.len()];

struct Tagged;
#[global_allocator]
static ALLOC: Tagged = Tagged;

// GlobalAlloc's default realloc copies the requested data into a new allocation.
// SAFETY: both operations use the same checked, extended layout, retain the
// requested alignment and only access our byte beyond the caller's region.
unsafe impl GlobalAlloc for Tagged {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let n = layout.size();
        let Ok(extra) = Layout::from_size_align(n + 1, layout.align()) else {
            return std::ptr::null_mut();
        };
        let ptr = unsafe { System.alloc(extra) };
        if !ptr.is_null() {
            let id = SITE.try_with(Cell::get).unwrap_or(0);
            unsafe { ptr.add(n).write(id) };
            if id != 0 {
                let c = &COUNTS[id as usize];
                let bin = match n {
                    0..=32 => 0,
                    33..=128 => 1,
                    129..=512 => 2,
                    _ => 3,
                };
                c.bins[bin].fetch_add(1, Relaxed);
                c.bytes.fetch_add(n, Relaxed);
                c.peak.fetch_max(c.live.fetch_add(n, Relaxed) + n, Relaxed);
            }
        }
        ptr
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        let n = layout.size();
        let id = unsafe { ptr.add(n).read() };
        if id != 0 {
            COUNTS[id as usize].live.fetch_sub(n, Relaxed);
        }
        let extra = unsafe { Layout::from_size_align_unchecked(n + 1, layout.align()) };
        unsafe { System.dealloc(ptr, extra) };
    }
}

pub fn sample(boundary: &str) {
    let _scope = enter(0);
    let mut sites = serde_json::Map::new();
    for (name, c) in SITES.iter().zip(&COUNTS).skip(1) {
        let bins = c.bins.each_ref().map(|n| n.load(Relaxed));
        sites.insert(
            (*name).into(),
            serde_json::json!({
                "counts_by_size": bins, "allocated": c.bytes.load(Relaxed),
                "live": c.live.load(Relaxed), "peak": c.peak.load(Relaxed),
            }),
        );
    }
    eprintln!(
        "{}",
        serde_json::json!({"boundary": boundary, "sites": sites})
    );
}
