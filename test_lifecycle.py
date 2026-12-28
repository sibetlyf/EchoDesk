import tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import app,callwatch
from callwatch import Life,classify

class Flow(unittest.TestCase):
 def test_signals(self):
  window=[(2,'VideoMainWindow','腾讯会议')]
  self.assertEqual(classify('wemeet',window,'ended'),'ended')
  self.assertEqual(classify('wemeet',window,'reconnect'),'reconnect')
  self.assertEqual(classify('wemeet',[(9,'main','腾讯会议')]),'running')
  self.assertEqual(classify('feishu',[(9,'main','视频会议中')]),'possible')
  self.assertEqual(classify('zoom',[(10,'ZPContentViewWndClass','')]),'live')
  self.assertEqual(classify('teams',[], 'waiting'),'waiting')
 def test_timeout(self):
  life=Life(grace=15)
  events=[life.step(s,t) for t,s in [(0,'live'),(1,'live'),(2,'absent'),(16,'live'),(17,'live'),(18,'live')]]
  self.assertEqual(events,['','start','suspend','','finish',''])
  for t in range(3):life.step('running',21+t)
  self.assertEqual(life.phase,'idle')
 def test_permission(self):
  with patch.object(app.watch,'config',return_value=({},90)),self.assertRaises(ValueError):
   app.watch.set_rule({'key':'wemeet','mode':'auto','consent':False,'tracks':{'mic':1}})
 def test_idle_follows_storage_commit(self):
  from unittest.mock import Mock
  cap=Mock()
  cap.mid='finish';cap.readers=[];cap.errors=[];cap.cfg={'cloudAudio':True}
  cap.stop.is_set.return_value=True
  cap.work.empty.return_value=True
  seen=[]
  def commit(*args):seen.append(app.current is cap)
  with patch.multiple(app,current=cap,status=commit,agent_enabled=False):
   app.Capture.run(cap)
   self.assertEqual(seen,[True])
   self.assertIsNone(app.current)
 def test_realtime(self):
  sample=app.ROOT.parent/'meeting-ref/openasr/fixtures/zh_sample.wav'
  signal=app.mono(*app.sf.read(sample,dtype='float32'))
  signal=app.np.pad(signal,(0,160000))
  class Fake:
   i=0
   dropped=False
   def get_device_info_by_index(self,i):
    return dict(isLoopbackDevice=False,name='Replay',defaultSampleRate=16000,maxInputChannels=1)
   def open(self,**kwargs):return self
   def close(self):pass
   def terminate(self):pass
   def read(self,n,**kwargs):
    time.sleep(.099)
    if self.i==80000 and not self.dropped:
     self.dropped=True;raise OSError('disconnected')
    self.i+=n
    return signal[self.i-n:self.i].tobytes()
  with tempfile.TemporaryDirectory() as d,patch.multiple(app,DATA=Path(d),DB=Path(d)/'meeting.db'),patch.object(app.pa,'PyAudio',Fake),patch.object(app,'devices',return_value=[dict(name='Replay',loop=False,id=0)]):
   app.init()
   def emit(s):app.watch.apply('fixture','受控回放','auto',s,time.monotonic(),90,{'mic':{'name':'Replay'}})
   emit('live');self.assertIsNone(app.current)
   emit('live');cap=app.current;mid=cap.mid
   client=app.app.test_client()
   def control(op):return client.post('/api/meeting/'+mid+'/'+op,base_url='http://127.0.0.1:'+str(app.PORT),headers={'X-Session':app.TOKEN},json={}).status_code
   start=time.monotonic();first=None
   try:
    while time.monotonic()-start<20.2:
     if not first and any(cap.partial.values()):first=round(time.monotonic()-start,2)
     time.sleep(.04)
    emit('reconnect');self.assertTrue(cap.paused.is_set())
    self.assertEqual(control('resume'),400)
    emit('live');emit('live');self.assertFalse(cap.paused.is_set())
    self.assertEqual(control('pause'),200)
    emit('absent');emit('live');emit('live');self.assertTrue(cap.paused.is_set())
    self.assertEqual(control('resume'),200)
    self.assertEqual(mid,app.current.mid)
    emit('ended');self.assertFalse(cap.stop.is_set());emit('ended');self.assertTrue(cap.stop.is_set())
   finally:
    cap.stop.set()
    for _ in range(200):
     if app.current is None:break
     time.sleep(.05)
   with app.db() as c:
    events=[x[0] for x in c.execute("select kind from observations order by id")]
    text=''.join(x[0] for x in c.execute("select text from lines where m=? order by start",(mid,)))
    state=c.execute("select status from meetings where id=?",(mid,)).fetchone()[0]
   print('first draft seconds',first,'events',events,'final',text,'errors',cap.errors,flush=True)
   self.assertEqual(state,'已整理')
   self.assertIn('公园',text)
   self.assertTrue(first)
   self.assertEqual(events,['start','device_gap','device_back','suspend','resume','suspend','resume','suspend','finish'])
if __name__=='__main__':unittest.main()
