#[cfg(target_os = "macos")]
mod apple;
#[cfg(target_os = "macos")]
#[path = "../common/arithmetic.rs"]
mod arithmetic;

#[cfg(target_os = "macos")]
fn main() -> Result<(), String> {
    apple::run()
}

#[cfg(not(target_os = "macos"))]
fn main() -> Result<(), String> {
    Err("Metal evaluation requires a macOS GPU".into())
}
