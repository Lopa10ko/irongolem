use serde::Serialize;

#[derive(Clone, Copy, Serialize)]
pub struct Memory {
    pub peak_rss_bytes: u64,
    pub rss_bytes: u64,
    pub heap_bytes: usize,
}

pub fn snapshot() -> Result<Memory, String> {
    let mut usage = std::mem::MaybeUninit::<libc::rusage>::uninit();
    let mut task = std::mem::MaybeUninit::<libc::proc_taskinfo>::uninit();
    let mut heap = std::mem::MaybeUninit::<libc::malloc_statistics_t>::uninit();
    let size = std::mem::size_of::<libc::proc_taskinfo>() as i32;
    // SAFETY: macOS fills these fixed-size structures. Check the two fallible
    // calls before reading. A null zone requests statistics across all zones.
    unsafe {
        if libc::getrusage(libc::RUSAGE_SELF, usage.as_mut_ptr()) != 0
            || libc::proc_pidinfo(
                libc::getpid(),
                libc::PROC_PIDTASKINFO,
                0,
                task.as_mut_ptr().cast(),
                size,
            ) != size
        {
            return Err(std::io::Error::last_os_error().to_string());
        }
        libc::malloc_zone_statistics(std::ptr::null_mut(), heap.as_mut_ptr());
        Ok(Memory {
            peak_rss_bytes: usage.assume_init().ru_maxrss as u64,
            rss_bytes: task.assume_init().pti_resident_size,
            heap_bytes: heap.assume_init().size_in_use,
        })
    }
}
