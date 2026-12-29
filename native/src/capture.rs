//! Shared-mode WASAPI. The reader thread initializes COM and owns the stream.
//! No COM pointers or buffer leases cross the DLL boundary.
use std::time::{Duration, Instant};
use std::{ptr, slice, thread};
use windows::core::Result;
use windows::Win32::{Media::Audio::*, System::Com::*};

const RATE: u32 = 48_000;
const LIMIT: usize = 32;
const BLOCK: usize = 4800;

struct Endpoint {
    client: IAudioClient,
    reader: IAudioCaptureClient,
    channels: usize,
    id: Vec<u16>,
    tail: Vec<f32>,
}

impl Drop for Endpoint {
    fn drop(&mut self) {
        unsafe {
            let _ = self.client.Stop();
        }
    }
}

unsafe fn endpoint(system: bool) -> Result<(IMMDevice, Vec<u16>)> {
    let devices: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)?;
    let device =
        devices.GetDefaultAudioEndpoint(if system { eRender } else { eCapture }, eConsole)?;
    let name = device.GetId()?;
    let id = name.as_wide().to_vec();
    CoTaskMemFree(Some(name.0.cast()));
    Ok((device, id))
}

impl Endpoint {
    unsafe fn start(system: bool, device: IMMDevice, id: Vec<u16>) -> Result<Self> {
        let client: IAudioClient = device.Activate(CLSCTX_ALL, None)?;
        let mix = client.GetMixFormat()?;
        let n = (*mix).nChannels;
        CoTaskMemFree(Some(mix.cast()));
        // Let the system handle non-stereo, non-48k and vendor-specific layouts
        // via the existing compatibility reader if shared mode refuses conversion.
        if n == 0 || n as usize > LIMIT {
            return Err(windows::Win32::Foundation::E_INVALIDARG.into());
        }
        let format = WAVEFORMATEX {
            wFormatTag: 3,
            nChannels: n,
            nSamplesPerSec: RATE,
            nAvgBytesPerSec: RATE * n as u32 * 4,
            nBlockAlign: n * 4,
            wBitsPerSample: 32,
            cbSize: 0,
        };
        let flags = AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM
            | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY
            | if system {
                AUDCLNT_STREAMFLAGS_LOOPBACK
            } else {
                0
            };
        client.Initialize(AUDCLNT_SHAREMODE_SHARED, flags, 2_000_000, 0, &format, None)?;
        let reader = client.GetService()?;
        client.Start()?;
        Ok(Self {
            client,
            reader,
            channels: n as usize,
            id,
            tail: Vec::new(),
        })
    }

    unsafe fn packet(&mut self, buffer: &mut Vec<f32>) -> Result<bool> {
        if self.reader.GetNextPacketSize()? == 0 {
            return Ok(false);
        }
        let (mut data, mut frames, mut flags) = (ptr::null_mut(), 0, 0);
        self.reader
            .GetBuffer(&mut data, &mut frames, &mut flags, None, None)?;
        let count = frames as usize * self.channels;
        if flags & AUDCLNT_BUFFERFLAGS_SILENT.0 as u32 != 0 || data.is_null() {
            buffer.resize(buffer.len() + count, 0.0);
        } else {
            buffer.extend_from_slice(slice::from_raw_parts(data.cast::<f32>(), count));
        }
        self.reader.ReleaseBuffer(frames)?;
        Ok(frames != 0)
    }
}

pub struct Capture {
    system: bool,
    input: Endpoint,
    check: Instant,
    clock: Instant,
    buffer: Vec<f32>,
}

impl Capture {
    unsafe fn read(&mut self, out: &mut [f32]) -> Result<bool> {
        let now = Instant::now();
        let mut changed = false;
        if now >= self.check {
            let (device, id) = endpoint(self.system)?;
            if self.input.id != id {
                self.input = Endpoint::start(self.system, device, id)?;
                changed = true;
            }
            self.check = now + Duration::from_millis(750);
        }
        // Anchor silent loopback to the stream clock, not successive sleep
        // intervals. Otherwise scheduler overshoot accumulates on every block.
        if changed || now.saturating_duration_since(self.clock) > Duration::from_millis(300) {
            self.clock = now;
        }
        self.clock += Duration::from_millis(100);
        let n = self.input.channels;
        let needed = n * out.len();
        let buf = &mut self.buffer;
        buf.clear();
        buf.append(&mut self.input.tail);
        // Loopback may emit no packets while the output is idle.
        while buf.len() < needed {
            if self.input.packet(buf)? {
                continue;
            }
            // A partial packet at the deadline is normal on a busy device.
            // Allow two extra device periods before padding a short read.
            let grace = if buf.is_empty() { 0 } else { 30 };
            let deadline = self.clock + Duration::from_millis(grace);
            let remaining = deadline.saturating_duration_since(Instant::now());
            if remaining.is_zero() {
                buf.resize(needed, 0.);
                break;
            }
            thread::sleep(remaining.min(Duration::from_millis(8)));
        }
        self.input.tail.extend_from_slice(&buf[needed..]);
        downmix(&buf[..needed], n, out);
        Ok(changed)
    }
}

fn downmix(input: &[f32], n: usize, out: &mut [f32]) {
    if n == 1 {
        out.copy_from_slice(input);
        return;
    }
    let mut energy = [0f64; LIMIT];
    let mut sum_power = 0f64;
    for (dst, row) in out.iter_mut().zip(input.chunks_exact(n)) {
        let mut sum = 0f32;
        for (s, power) in row.iter().zip(energy.iter_mut()) {
            *power += (*s as f64).powi(2);
            sum += s;
        }
        sum_power += (sum as f64).powi(2);
        *dst = sum;
    }
    let active = energy[..n].iter().filter(|x| **x > 0.).count();
    if active == 0 {
        return;
    }
    if sum_power < 0.12 * energy[..n].iter().sum::<f64>() {
        let mut best = 0;
        for i in 1..n {
            if energy[i] > energy[best] {
                best = i;
            }
        }
        for (dst, row) in out.iter_mut().zip(input.chunks_exact(n)) {
            *dst = row[best];
        }
    } else {
        for dst in out {
            *dst /= active as f32;
        }
    }
}

#[no_mangle]
pub unsafe extern "C" fn audio_mix(
    input: *const f32,
    rows: usize,
    n: usize,
    out: *mut f32,
) -> bool {
    if input.is_null() || out.is_null() || rows > 48000 || !(1..=LIMIT).contains(&n) {
        return false;
    }
    downmix(
        slice::from_raw_parts(input, rows * n),
        n,
        slice::from_raw_parts_mut(out, rows),
    );
    true
}

#[no_mangle]
pub unsafe extern "C" fn audio_open(system: bool) -> *mut Capture {
    let input = endpoint(system).and_then(|(device, id)| Endpoint::start(system, device, id));
    match input {
        Ok(input) => Box::into_raw(Box::new(Capture {
            system,
            input,
            clock: Instant::now(),
            check: Instant::now() + Duration::from_millis(750),
            buffer: Vec::new(),
        })),
        Err(_) => ptr::null_mut(),
    }
}

#[no_mangle]
pub unsafe extern "C" fn audio_read(c: &mut Capture, out: *mut f32, frames: usize) -> i32 {
    if frames != BLOCK || out.is_null() {
        return -1;
    }
    match c.read(slice::from_raw_parts_mut(out, frames)) {
        Ok(changed) => changed as i32,
        Err(_) => -1,
    }
}

#[no_mangle]
pub unsafe extern "C" fn audio_close(c: *mut Capture) {
    if !c.is_null() {
        drop(Box::from_raw(c));
    }
}

#[test]
fn cancellation_and_silent_channels() {
    for right in [-1., 0., 1.] {
        let mut out = [0.; 2];
        downmix(&[1., right, -1., -right], 2, &mut out);
        assert_eq!(out, [1., -1.]);
    }
}
