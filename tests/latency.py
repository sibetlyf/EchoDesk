"""Paired timing of capture partial policy on a synthetic local reference. No microphone."""
import sys,time,statistics
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import speech,app
import soundfile as sf
import numpy as np
x,sr=sf.read(sys.argv[1],dtype="float32")
x=speech.mono(x.reshape(-1,1),sr)
x=np.concatenate([x,np.zeros(16000,dtype=np.float32)])
def measure(old):
    vad=speech.detector(.42 if old else .38)
    count=0;first=None;work=0
    for k in range(0,len(x),1600):
        vad.accept_waveform(x[k:k+1600])
        if not vad.empty():
            t=time.perf_counter()
            final=speech.transcribe(vad.front.samples)
            elapsed=time.perf_counter()-t
            return (round(first or 0),round((k+1600)/16+elapsed*1000),round(work*1000),count,final)
        if vad.is_speech_detected() and (k//10880!=(k+1600)//10880 if old else app.partial_due(k+1600,1600,k+1600-vad.current_segment.start)):
            chunk=np.asarray(vad.current_segment.samples,dtype=np.float32)
            if len(chunk)>(8000 if old else 5600):
                t=time.perf_counter()
                val=speech.transcribe(chunk)
                elapsed=time.perf_counter()-t
                work+=elapsed;count+=1
                if not first and val:first=(k+1600)/16+elapsed*1000
    raise ValueError("no voice")
speech.transcribe(x)
results={True:[],False:[]}
for i in range(5):
    for old in (bool(i%2),not bool(i%2)):results[old].append(measure(old))
for old,values in results.items():
    print('baseline' if old else 'new', [statistics.median(x) for x in list(zip(*values))[:4]],values[0][-1])
assert len({row[-1] for values in results.values() for row in values})==1
