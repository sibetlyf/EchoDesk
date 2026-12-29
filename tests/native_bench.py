"""Replay both complete far-field recordings through 100ms 48 kHz stereo blocks.
No audio or transcript is saved. References only enter the scorer after decoding.
"""
from long_meeting import load, errors, clean
from compare_archives import windows
import speech
import native_core as core
import numpy as np
import soxr
from time import perf_counter

for sample in range(2):
    audio,_,reference = load(sample)
    model='paraformer-zh-2023-09-14'
    speech.transcribe(audio[:16000],'zh','',model)
    # Recreate 48kHz input in bounded batches, then restore the real capture cadence.
    def replay():
        for i in range(0,len(audio),16000*30):
            mono=soxr.resample(audio[i:i+16000*30],16000,48000)
            pcm=np.column_stack((mono,mono))
            for j in range(0,len(pcm),4800):
                yield pcm[j:j+4800]

    print('sample',sample,'native',bool(core.lib),flush=True)
    times=[]
    out=[]
    for chunk in replay():
        start=perf_counter()
        out.append(speech.mono(chunk,48000))
        times.append((perf_counter()-start)*1e6)
    x=np.concatenate(out)
    assert len(x)==len(audio)
    start=perf_counter()
    text=clean(''.join(speech.transcribe(x[a:b],'zh','',model) for a,b in windows(x)))
    print('conversion us median/p95',np.round(np.percentile(times,[50,95]),2),
          'decode seconds',round(perf_counter()-start,2),'ref',len(reference),
          'errors',errors(reference,text),flush=True)
