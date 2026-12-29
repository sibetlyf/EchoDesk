"""Dual default WASAPI path using isolated 48 kHz replay endpoints only."""
from pathlib import Path
from unittest.mock import patch
import sys,tempfile,time
import numpy as np
from scipy.signal import resample_poly

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import app,default_audio,speech

original,sr=app.sf.read(root.parent/'meeting-ref/openasr/fixtures/zh_sample.wav',dtype='float32')
parts=list(speech.segments(original))
assert len(parts)==2 and sr==16000

class Replay:
    def __init__(self,track,source):
        self.id=track
        self.offset=0
        y=resample_poly(source,3,1)
        self.data=np.stack([y,-y],1) if track=='system' else np.stack([y*.025,np.zeros_like(y)],1)
    def recorder(self,samplerate,blocksize):
        assert samplerate==48000
        return self
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def record(self,numframes):
        time.sleep(.07)
        chunk=self.data[self.offset:self.offset+numframes]
        self.offset+=numframes
        return np.pad(chunk,((0,numframes-len(chunk)),(0,0)))

devices={key:Replay(key,p[1]) for key,p in zip(('mic','system'),parts)}
with tempfile.TemporaryDirectory() as tmp,patch.multiple(app,DATA=Path(tmp),DB=Path(tmp)/'case.sqlite'),patch.object(default_audio.native_core,'Endpoint',side_effect=OSError('replay only')),patch.object(default_audio,'default_endpoint',side_effect=devices.get),patch.object(app,'devices',return_value=[]),patch.object(app.pa,'PyAudio'):
    app.init()
    mid=app.begin_auto('fixture','回放',{k:dict(default=True) for k in devices})
    cap=app.current
    deadline=time.monotonic()+28
    try:
        while not all(d.offset>=len(d.data)+48000 for d in devices.values()):
            assert time.monotonic()<deadline,cap.errors
            time.sleep(.08)
    finally:
        cap.stop.set()
        while app.current and time.monotonic()<deadline:time.sleep(.08)
    assert app.current is None and not cap.errors,cap.errors
    with app.db() as c:
        texts={k:''.join(r[0] for r in c.execute('select text from lines where m=? and track=? order by start',(mid,k))) for k in devices}
    print(texts)
    assert '公园' in texts['mic'] and '公园' not in texts['system']
    assert '麻婆豆腐' in texts['system'] and '麻婆豆腐' not in texts['mic']
    for key,d in devices.items():
        wav,rate=app.sf.read(app.audio_path(mid,key))
        ref=d.data[::3,0]
        corr=np.corrcoef(wav[:len(ref)],ref)[0,1]
        print(key,rate,'correlation',round(corr,5))
        assert corr>.99
