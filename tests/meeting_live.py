"""Replay real meetings through both recorder threads at wall time. No physical device."""
from meeting_bench import *
from pathlib import Path
import app,tempfile
class Paced(Source):
    def __init__(self,x):
        super().__init__(x)
        self.x=np.pad(self.x,((0,48000*30),(0,0)))
        self.next=None
    def record(self,numframes):
        self.next=(self.next or time.monotonic())+numframes/48000
        time.sleep(max(0,self.next-time.monotonic()))
        return super().record(numframes)

if '--from-long' in sys.argv:
    from long_meeting import load
    test = {}
    for i,track in enumerate(('mic','system')):
        pcm,rows,_ = load(i)
        # Fixed duration, independent of the transcript.
        duration=45*16000
        reference=clean(''.join(t for a,b,n,t in rows if a<duration))
        test[track]=(str(i),np.column_stack([pcm[:duration]]*2),reference,0,0)
else:
    cases0=list(cases(0))
    test={'mic':cases0[0],'system':cases0[2]}
devices={k:Paced(x[1]) for k,x in test.items()}
first={}
latency=[]
def main(model):
    with tempfile.TemporaryDirectory() as tmp,patch.multiple(app,DATA=Path(tmp),DB=Path(tmp)/'case.sqlite'),patch.object(default_audio.native_core,'Endpoint',side_effect=OSError('replay only')),patch.object(default_audio,'default_endpoint',side_effect=devices.get),patch.object(app,'devices',return_value=[]),patch.object(app.pa,'PyAudio'):
        app.init()
        with app.db() as c:app.engine.configure(c,dict(asr=model,language='zh',farGain=True),True)
        start=time.monotonic()
        mid=app.begin_auto('fixture','AliMeeting',{k:dict(default=True) for k in devices})
        cap=app.current
        seen=set()
        duration=max(len(x[1])/16000 for x in test.values())
        try:
            while time.monotonic()-start<duration+1.4:
                time.sleep(.05)
                for k,text in cap.partial.copy().items():
                    if text:first.setdefault(k,round(time.monotonic()-start,3))
                with app.db() as c:
                    for row in c.execute("select id,track,stop from lines where m=?",(mid,)):
                        if row[0] not in seen:
                            seen.add(row[0])
                            latency.append(time.monotonic()-start-row[2]/16000)
        finally:
            cap.stop.set()
            while app.current and time.monotonic()-start<duration+30:time.sleep(.05)
        assert not cap.errors and app.current is None,cap.errors
        with app.db() as c:
            assert c.execute("select status from meetings where id=?",(mid,)).fetchone()[0]=='已整理'
            for k,(name,x,ref,_,_) in test.items():
                raw=sf.read(app.audio_path(mid,k),dtype='float32')[0]
                out=clean(''.join(r[0] for r in c.execute('select text from lines where m=? and track=? order by start',(mid,k))))
                assert out and len(raw)>=len(x)
                print(model,name,k,len(ref),distance(ref,out),first.get(k),len(raw)/16000)
        print('commits',len(latency),'p50/p95 after segment endpoint',np.round(np.percentile(latency,[50,95]),3))
main(models[int(sys.argv[1])])
