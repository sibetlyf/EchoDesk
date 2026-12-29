"""In-memory WASAPI loopback smoke. No device changes, sound output, saving or upload."""
from pathlib import Path
import sys, time, pythoncom
sys.path.insert(0,str(Path.cwd()))
import native_core

pythoncom.CoInitialize()
try:
    stream=native_core.Endpoint('system')
    try:
        start=time.monotonic()
        for _ in range(100):
            buf,changed=stream.read()
            assert len(buf)==19200
        elapsed=time.monotonic()-start
        print('WASAPI loopback 100 x 4800 frames',round(elapsed,3))
        assert 9.7 < elapsed < 10.3
    finally:
        stream.close()
finally:
    pythoncom.CoUninitialize()
