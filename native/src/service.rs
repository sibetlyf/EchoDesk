//! One calendar supervisor per desktop process. Never run Python on a foreign thread.
use std::sync::{Condvar, Mutex};
use std::time::Duration;

static WAKE: Condvar = Condvar::new();
static DIRTY: Mutex<bool> = Mutex::new(false);

#[no_mangle]
pub extern "C" fn calendar_wake() {
    *DIRTY.lock().unwrap() = true;
    WAKE.notify_one();
}

#[no_mangle]
pub extern "C" fn calendar_run(tick: extern "C" fn() -> u32) {
    loop {
        // Coalesce commits while busy. Do not let unrelated database writes
        // cause the calendar to spin or starve the audio reader.
        let before = std::time::Instant::now();
        let delay = tick();
        if delay == 0 {
            return;
        }
        let dirty = DIRTY.lock().unwrap();
        let (mut dirty, _) = WAKE
            .wait_timeout_while(
                dirty,
                Duration::from_millis(delay.clamp(450, 4000) as u64),
                |pending| !*pending,
            )
            .unwrap();
        *dirty = false;
        drop(dirty);
        if let Some(left) = Duration::from_millis(100).checked_sub(before.elapsed()) {
            std::thread::sleep(left);
        }
    }
}
