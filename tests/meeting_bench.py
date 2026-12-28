"""AliMeeting Eval far. See docs/meeting-benchmark.md. Never saves speech or transcript."""
from pathlib import Path
import sys,time,re,json,ctypes,io
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import speech as s,default_audio
base=Path('.scratch/ali28')
models=['sensevoice','paraformer-zh-2023-09-14','whisper-tiny','whisper-base','whisper-small']
def clean(x):
    x=re.sub(r'<[^>]*>|\[[^\]]*\]','',x)
    buf=ctypes.create_unicode_buffer(len(x)*2+8)
    if not ctypes.windll.kernel32.LCMapStringW(0x804,0x02000000,x,-1,buf,len(buf)):raise ValueError()
    return ''.join(i for i in buf.value.lower() if i.isalnum())
def distance(a,b):
    d=list(range(len(b)+1))
    for i,c in enumerate(a,1):
        q=[i]
        for j,t in enumerate(b,1):
            q.append(min(d[j]+1,q[-1]+1,d[j-1]+int(c!=t)))
        d=q
    return d[-1]
def cases(group):
    files=sorted(base.glob('*.TextGrid'))
    for path in (files if group==2 else files[group::2]):
        text=path.read_text('utf-8-sig')
        rows=[]
        for tier in text.split('class = "IntervalTier"')[1:]:
            name=re.search('name = "([^"]+)"',tier)[1]
            for a,b,t in re.findall(r'xmin = ([\d.]+)\s+xmax = ([\d.]+)\s+text = "([^"]*)"',tier):
                if clean(t):rows.append((float(a),float(b),name,t))
        rows.sort()
        start=next(a for a,b,n,t in rows if a>=(105 if group==2 else 5))
        stop=start+40
        spans=[r for r in rows if r[0]<stop and r[1]>start]
        while max(r[1] for r in spans)>stop:
            stop=max(r[1] for r in spans)
            spans=[r for r in rows if r[0]<stop and r[1]>start]
        start=min(r[0] for r in spans)
        assert stop<209
        a=int(start*16000);b=int(stop*16000)
        x,sr=sf.read(next(base.glob(path.stem+'*.wav')),start=a,stop=b,dtype='float32')
        assert sr==16000 and len(x)==b-a
        ref=clean(''.join(r[3] for r in spans))
        yield path.stem,x,ref,len(set(r[2] for r in spans)),start
class Source:
    id='fixture'
    def __init__(self,x):self.x=resample_poly(x,3,1,axis=0);self.i=0
    def recorder(self,**kw):return self
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def record(self,numframes):
        a=self.i;self.i+=numframes
        return self.x[a:self.i]
def capture(x):
    dev=Source(x)
    f=default_audio.Follow('system')
    with patch.object(default_audio,'default_endpoint',return_value=dev):
        out=np.concatenate([s.mono(np.frombuffer(f.read(4800),'float32'),48000) for i in range(0,len(x),1600)])
        f.close()
    stream=io.BytesIO()
    sf.write(stream,out,16000,format='WAV',subtype='PCM_16')
    stream.seek(0)
    return sf.read(stream,dtype='float32')[0]
def chunks(x,silence=.38,adaptive=False):
    v=s.detector(silence)
    gain=s.RecognitionGain()
    for i in range(0,len(x),1600):
        block=x[i:i+1600]
        if adaptive:
            block=gain.apply(block)
        v.accept_waveform(block)
        if i+1600>=len(x):v.flush()
        while not v.empty():
            p=v.front
            yield np.array(p.samples,dtype='float32')
            v.pop()
def decode(x,m,mode):
    out=[]
    if 'hp' in mode:
        from scipy.signal import butter,sosfilt
        x=sosfilt(butter(2,80,fs=16000,btype='highpass',output='sos'),x).astype('float32')
    if 'gain' in mode:x=np.clip(x*12,-1,1)
    for chunk in chunks(x,.85 if 'long' in mode else .38,'adaptive' in mode or 'auto' in mode):
        parts=[chunk] if 'whole' in mode else [p for _,p,_ in s.attributed_turns(chunk)]
        for p in parts:out.append(s.transcribe(p,'zh','',m))
    return clean(''.join(out)),len(out)
def bench(group,keys,modes):
    data=list(cases(group))
    for m in keys:
        s.recognizer('zh',m)
        for mode in modes:
            for name,x,ref,count,start in data:
                t=time.perf_counter()
                y=x.mean(axis=1) if mode.startswith('mix') else x[:,0] if mode.startswith('raw') else capture(x)
                pred,n=decode(y,m,mode)
                elapsed=time.perf_counter()-t
                print(json.dumps(dict(group=group,model=m,mode=mode,name=name,start=start,speakers=count,seconds=len(x)/16000,ref=len(ref),hyp=len(pred),errors=distance(ref,pred),elapsed=round(elapsed,3),chunks=n)),flush=True)
if __name__=='__main__':
    bench(int(sys.argv[1]),[models[int(i)] for i in sys.argv[2]],sys.argv[3:])
