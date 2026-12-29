"""Replay real meetings through both recorder threads at wall time. No physical device."""
import os,re,json
if __name__!='__main__':raise ImportError('Run only as a standalone public-sample benchmark')
if os.getenv('ECHODESK_PUBLIC_BENCH')!='yes':raise SystemExit('Set ECHODESK_PUBLIC_BENCH=yes to upload public Eval clips to DashScope (billable)')
host=os.getenv('DASHSCOPE_WORKSPACE','')
if host and not re.fullmatch('[a-z0-9-]+',host):raise ValueError('workspace')
host=host+'.cn-beijing.maas.aliyuncs.com' if host else 'dashscope.aliyuncs.com'
private=dict(audioURL='wss://'+host+'/api-ws/v1/inference',audioModel='paraformer-realtime-v2',_audioToken=os.environ.pop('DASHSCOPE_API_KEY'))
import sys
sys.path.insert(0,'tests')
from meeting_bench import *
from pathlib import Path
import app,tempfile
from unittest.mock import Mock
class Paced(Source):
    def __init__(self,x):
        super().__init__(x)
        self.x=np.pad(self.x,((0,48000*30),(0,0)))
        self.next=None
    def record(self,numframes):
        self.next=(self.next or time.monotonic())+numframes/48000
        time.sleep(max(0,self.next-time.monotonic()))
        return super().record(numframes)

cases0=list(cases(0))
def pair(a,b):
 return (a[0]+'+'+b[0],np.concatenate((a[1],np.zeros((16000,2),dtype='float32'),b[1])),a[2]+b[2],0,0)
cases0[0]=pair(cases0[0],cases0[1])
cases0[2]=pair(cases0[2],cases0[3])
test={'mic':cases0[0],'system':cases0[2]}
devices={k:Paced(x[1]) for k,x in test.items()}
first={}
latency=[]
def main(model):
    with tempfile.TemporaryDirectory() as tmp,patch.multiple(app,DATA=Path(tmp),DB=Path(tmp)/'case.sqlite'),patch.object(default_audio.native_core,'Endpoint',side_effect=OSError('replay only')),patch.object(default_audio,'default_endpoint',side_effect=devices.get),patch.object(app,'devices',return_value=[]),patch.object(app.pa,'PyAudio'):
        app.init()
        app.agent_enabled=True
        app.agent.schedule=Mock()
        with app.db() as c:app.engine.configure(c,dict(asr=model,agent=False,cloudReview=True,reviewAudio=True,language='zh',farGain=True,cloudAudio=True,audioConsent=True,audioURL=private['audioURL'],audioModel=private['audioModel'],audioToken=private['_audioToken']),True)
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
        print('end',cap.network,cap.incomplete,[v.failures for v in cap.links.values()])
        assert not cap.errors and app.current is None,cap.errors
        with app.db() as c:
            while time.monotonic()-start<duration+140 and c.execute("select status from meetings where id=?",(mid,)).fetchone()[0]=='复核中':time.sleep(.2)
            rec=c.execute("select original,proposal,phase,source from rereads where mid=?",(mid,)).fetchone()
            assert rec and rec[2] in ('已采用','待核对') and rec[3].startswith('云端'),tuple(rec[2:]) if rec else 'missing'
            print('review',rec[2],round(time.monotonic()-start-duration-1.4,2),app.agent.schedule.call_count)
            for k,(name,x,ref,_,_) in test.items():
                raw=sf.read(app.audio_path(mid,k),dtype='float32')[0]
                for source in range(2):
                    out=clean(''.join(r['text'] for r in json.loads(rec[source]) if r['track']==k))
                    print(['live','file'][source],name,len(ref),distance(ref,out))
                assert out and len(raw)>=len(x)
                print(model,name,k,len(ref),distance(ref,out),first.get(k),len(raw)/16000)
        print('commits',len(latency),'p50/p95 after segment endpoint',np.round(np.percentile(latency,[50,95]),3))
main(models[0])
