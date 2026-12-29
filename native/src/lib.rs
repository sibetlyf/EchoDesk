//! The Python bridge owns each handle until the last worker has stopped.
mod capture;
mod dispatch;
mod service;

#[no_mangle]
pub extern "C" fn echo_abi() -> u32 {
    1
}
