"""Paired VAD replay at different device-frame offsets, actual ASR. Audio stays local."""
from pathlib import Path
import sys,time,statistics
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app,speech,numpy as np,soundfile as sf
path=Path(__file__).resolve().parents[2]/'meeting-ref/openasr/fixtures/zh_sample.wav'
speech_audio,sr=sf.read(path,dtype='float32')
speech_audio=speech.mono(speech_audio,sr)
speech.transcribe(speech_audio[:16000])
def run(pad,old):
    audio=np.pad(speech_audio,(pad,16000))
    vad=speech.detector(.38)
    first=None
    work=0
    n=0
    for k in range(0,len(audio),1600):
        end=k+1600
        vad.accept_waveform(audio[k:end])
        if not vad.empty():
            text=speech.transcribe(vad.front.samples)
            assert first and text
            return round(first),n,round(work*1000),text
        if not vad.is_speech_detected():continue
        elapsed=end-vad.current_segment.start
        stride=8000 if elapsed<=24000 else 16000
        if (end//stride!=k//stride) if old else app.partial_due(end,1600,elapsed):
            x=np.asarray(vad.current_segment.samples,dtype='float32')
            if len(x)>5600:
                t=time.perf_counter()
                value=speech.transcribe(x)
                latency=time.perf_counter()-t
                n+=1
                work+=latency
                if not first and value:first=(end-pad)/16+latency*1000
    raise RuntimeError('no utterance')
results={True:[],False:[]}
for i in range(10):
    for old in (bool(i%2),not bool(i%2)):
        results[old].append(run(1600*i,old))
    assert results[True][-1][-1]==results[False][-1][-1]
for old,rows in results.items():
    series=list(zip(*rows))
    print('1.4.1' if old else 'new','first values ms',series[0],'median first/count/work',*[statistics.median(s) for s in series[:-1]])
print('PASS 10 identical paired final utterances')
