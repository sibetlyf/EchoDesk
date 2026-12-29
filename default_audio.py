"""WASAPI default endpoints. Each capture reader owns its COM client."""
import time
import native_core
import numpy as np


def default_endpoint(track):
    import soundcard as sc
    if track=='mic':
        return sc.default_microphone()
    return sc.get_microphone(sc.default_speaker().id,include_loopback=True)


class Follow:
    def __init__(self,track,*,native=False):
        self.try_native = native and native_core.lib is not None
        self.endpoint = None
        self.track=track
        self.source=None
        self.next_check=0
        self.identifier=None
        self.changed=False

    def close(self):
        if self.endpoint is not None:
            self.endpoint.close()
            self.endpoint = None
        source,self.source=self.source,None
        if source:
            try:source.__exit__(None,None,None)
            except (OSError,RuntimeError):pass

    def read(self,n,**kwargs):
        if self.try_native and n == 4800:
            try:
                if self.endpoint is None:
                    self.endpoint = native_core.Endpoint(self.track)
                raw, changed = self.endpoint.read()
                self.changed |= changed
                return raw
            except OSError:
                self.changed = self.endpoint is not None
                self.close()
                self.try_native = False
        try:
            if self.source is None or time.monotonic()>=self.next_check:
                dev=default_endpoint(self.track)
                self.next_check=time.monotonic()+.75
                if self.source is None or self.identifier!=dev.id:
                    self.close()
                    source=dev.recorder(samplerate=48000,blocksize=2400)
                    source.__enter__()
                    self.source=source
                    self.changed |= self.identifier is not None
                    self.identifier=dev.id
            # Request all channels to avoid the single-channel WASAPI capture issue.
            chunk=self.source.record(numframes=n)
            from speech import downmix
            return np.asarray(downmix(chunk),dtype='float32').tobytes()
        except (OSError,RuntimeError,ValueError,IndexError) as exc:
            self.close()
            raise OSError('系统默认设备暂时不可用') from exc
