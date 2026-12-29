"""Versioned ABI for the optional in-process Rust runtime. No model ownership here."""
import ctypes as ct
import itertools
import os
import queue
import sys
import weakref
from pathlib import Path

import numpy as np

PTR, SIZE, ID = ct.c_void_p, ct.c_size_t, ct.c_uint64
TICK = ct.CFUNCTYPE(ct.c_uint32)


def _load():
    if sys.platform != 'win32' or os.getenv('ECHODESK_NATIVE') == '0':
        return None
    root = Path(__file__).resolve().parent
    folder = root / 'native'
    if not getattr(sys, 'frozen', False):
        folder = folder / 'target' / 'release'
    try:
        lib = ct.CDLL(str(folder / 'echo_core.dll'))
        if lib.echo_abi() != 1:
            return None
        functions = {
            'queue_new': (PTR,), 'queue_free': (None, PTR),
            'queue_push': (ID, PTR, SIZE, ID), 'queue_pop': (ID, PTR, ct.c_uint32),
            'queue_depth': (SIZE, PTR),
            'audio_open': (PTR, ct.c_bool), 'audio_close': (None, PTR),
            'audio_read': (ct.c_int32, PTR, PTR, SIZE),
            'audio_mix': (ct.c_bool, PTR, SIZE, SIZE, PTR),
            'calendar_wake': (None,), 'calendar_run': (None, TICK)
        }
        for name, (result, *args) in functions.items():
            func = getattr(lib, name)
            func.argtypes, func.restype = args, result
        return lib
    except (OSError, AttributeError):
        return None


lib = _load()


class Endpoint:
    """Create, read and close on one COM-initialized capture thread."""
    def __init__(self, track):
        self.handle = lib.audio_open(track == 'system')
        if not self.handle:
            raise OSError('WASAPI 设备不支持本机采集格式')
        self.buffer = np.empty(4800, dtype=np.float32)

    def read(self):
        status = lib.audio_read(self.handle, self.buffer.ctypes.data, len(self.buffer))
        if status < 0:
            raise OSError('WASAPI 设备已断开')
        return self.buffer.tobytes(), bool(status)

    def close(self):
        if self.handle:
            lib.audio_close(self.handle)
            self.handle = None


def mix(samples):
    if lib is None or samples.dtype != np.float32 or not samples.flags.c_contiguous:
        return None
    rows, channels = samples.shape
    if rows > 48000 or not samples.flags.aligned or not rows:
        return None
    out = np.empty(rows, dtype=np.float32)
    if lib.audio_mix(samples.ctypes.data, rows, channels, out.ctypes.data):
        return out


class Dispatch:
    """One consumer. CPython owns payloads, Rust orders tokens and coalesces drafts."""
    def __init__(self):
        self._handle = lib.queue_new()
        weakref.finalize(self, lib.queue_free, self._handle)
        self._ids = itertools.count(1)
        self._jobs = {}

    def qsize(self):
        return lib.queue_depth(self._handle)

    def empty(self):
        return not self.qsize()

    def _post(self, lane, payload):
        token = 0
        if payload is not None:
            token = next(self._ids)
            self._jobs[token] = payload
        old = lib.queue_push(self._handle, lane, token)
        if old:
            del self._jobs[old]
            if old == token:
                raise queue.Full

    def put_nowait(self, job):
        self._post(0, job)

    def draft(self, track, payload=None):
        self._post(1 if track == 'mic' else 2, (track, payload) if payload else None)

    def get(self):
        token = lib.queue_pop(self._handle, 100)
        if not token:
            raise queue.Empty
        return self._jobs.pop(token)


class CompatibleDispatch:
    """Previous polling policy for machines without a compatible DLL."""
    def __init__(self):
        self.finals = queue.Queue(maxsize=150)
        self.pending = {}
        self.empty = self.finals.empty
        self.qsize = self.finals.qsize
        self.put_nowait = self.finals.put_nowait

    def draft(self, track, payload=None):
        if payload is None:
            self.pending.pop(track, None)
        else:
            self.pending[track] = payload

    def get(self):
        if self.empty() and self.pending:
            try:
                track = next(iter(self.pending.copy()))
                return track, self.pending.pop(track)
            except (KeyError, StopIteration):
                pass
        return self.finals.get(timeout=.035)


def dispatcher():
    return Dispatch() if lib is not None else CompatibleDispatch()
