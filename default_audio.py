"""WASAPI default endpoints. Each capture reader owns its COM client."""
import time
import numpy as np


def default_endpoint(track):
    import soundcard as sc
    if track=='mic':
        return sc.default_microphone()
    return sc.get_microphone(sc.default_speaker().id,include_loopback=True)


class Follow:
    def __init__(self,track):
        self.track=track
        self.source=None
        self.next_check=0
        self.identifier=None
        self.changed=False

    def close(self):
        source,self.source=self.source,None
        if source:
            try:source.__exit__(None,None,None)
            except (OSError,RuntimeError):pass

    def read(self,n,**kwargs):
        try:
            if self.source is None or time.monotonic()>=self.next_check:
                dev=default_endpoint(self.track)
                self.next_check=time.monotonic()+.75
                if self.source is None or self.identifier!=dev.id:
                    self.close()
                    source=dev.recorder(samplerate=48000,blocksize=2400)
                    source.__enter__()
                    self.source=source
                    self.changed=self.identifier is not None
                    self.identifier=dev.id
            # Request all channels to avoid the single-channel WASAPI capture issue.
            chunk=self.source.record(numframes=n)
            from speech import downmix
            return np.asarray(downmix(chunk),dtype='float32').tobytes()
        except (OSError,RuntimeError,ValueError,IndexError) as exc:
            self.close()
            raise OSError('系统默认设备暂时不可用') from exc
