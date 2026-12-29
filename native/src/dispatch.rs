//! Opaque job IDs only. Audio buffers and transcription results remain in Python.
use std::collections::VecDeque;
use std::sync::{Condvar, Mutex};
use std::time::Duration;

#[derive(Default)]
struct Jobs {
    finals: VecDeque<u64>,
    drafts: [u64; 2],
    next: usize,
}

impl Jobs {
    fn pop(&mut self) -> u64 {
        if let Some(id) = self.finals.pop_front() {
            return id;
        }
        for _ in 0..2 {
            let lane = self.next;
            self.next ^= 1;
            let id = std::mem::take(&mut self.drafts[lane]);
            if id != 0 {
                return id;
            }
        }
        0
    }
}

#[derive(Default)]
pub struct Dispatch {
    jobs: Mutex<Jobs>,
    ready: Condvar,
}

#[no_mangle]
pub extern "C" fn queue_new() -> *mut Dispatch {
    Box::into_raw(Box::default())
}

/// lane 0 = final, 1/2 = mic/system draft. 0 cancels a draft.
/// Returns a superseded ID or the incoming ID if the queue is full.
#[no_mangle]
pub extern "C" fn queue_push(q: &Dispatch, lane: usize, id: u64) -> u64 {
    let mut jobs = q.jobs.lock().unwrap();
    let old = match lane {
        0 if id != 0 && jobs.finals.len() < 150 => {
            jobs.finals.push_back(id);
            0
        }
        1 | 2 => std::mem::replace(&mut jobs.drafts[lane - 1], id),
        _ => return id,
    };
    drop(jobs);
    if id != 0 {
        q.ready.notify_one();
    }
    old
}

#[no_mangle]
pub extern "C" fn queue_pop(q: &Dispatch, timeout_ms: u32) -> u64 {
    let jobs = q.jobs.lock().unwrap();
    let (mut jobs, _) = q
        .ready
        .wait_timeout_while(jobs, Duration::from_millis(timeout_ms as u64), |j| {
            j.finals.is_empty() && j.drafts == [0, 0]
        })
        .unwrap();
    jobs.pop()
}

#[no_mangle]
pub extern "C" fn queue_depth(q: &Dispatch) -> usize {
    q.jobs.lock().unwrap().finals.len()
}

#[no_mangle]
pub unsafe extern "C" fn queue_free(q: *mut Dispatch) {
    if !q.is_null() {
        drop(Box::from_raw(q));
    }
}

#[test]
fn priorities() {
    let q = Dispatch::default();
    assert_eq!(queue_push(&q, 1, 3), 0);
    assert_eq!(queue_push(&q, 1, 4), 3);
    queue_push(&q, 2, 5);
    for id in 10..160 {
        assert_eq!(queue_push(&q, 0, id), 0);
    }
    assert_eq!(queue_push(&q, 0, 999), 999);
    for id in 10..160 {
        assert_eq!(queue_pop(&q, 0), id);
    }
    assert_eq!(queue_pop(&q, 0), 4);
    queue_push(&q, 1, 6);
    assert_eq!(queue_pop(&q, 0), 5);
    assert_eq!(queue_push(&q, 1, 0), 6);
    assert_eq!(queue_pop(&q, 0), 0);
}
