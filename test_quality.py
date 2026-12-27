from pathlib import Path
import unittest,time,tempfile,os
from unittest.mock import patch
import app,minutes,briefcase,engine
from analysis_engine import facts
class Quality(unittest.TestCase):
 def setUp(self):
  f=tempfile.TemporaryDirectory();self.addCleanup(f.cleanup)
  local=patch.multiple(app,DATA=Path(f.name),DB=Path(f.name)/'meet.db')
  local.start();self.addCleanup(local.stop)
  app.init()
 def test_template(self):
  with app.db() as c:
   c.execute("insert into meetings(id,title,status) values('f','项目复盘','已整理')")
   for i,(actor,phrase) in enumerate([('陈可','本次决定分批上线。'),('方圆','我负责周三提交测试清单。'),('陈可','风险是审批未通过。'),('宋宇','已完成阶段测试，进度为 60%。')]):
    app.add_line('f','text',i,i+1,phrase,speaker=actor,connection=c)
   rows=c.execute("select * from lines order by id").fetchall()
   import re
   for fmt,titles in [('standard',['会议要点','确认决策','行动项','风险与未决']),('project',['项目进度','关键决策','阻塞与风险','下一步']),('actions',['行动项','待确认信息']),('custom',['决策','任务','风险','未提及的资金测算'])]:
    cfg={'format':fmt,'template':'\n'.join('## '+t for t in titles)}
    text,a=minutes.assemble(c,'f',rows,cfg,'[819] 下个月批准 800 万[2]',[])
    self.assertEqual(re.findall(r'^## (.+)$',text,re.M),titles)
    self.assertNotIn('800',text)
    self.assertIn('方圆 | 周三',text)
    self.assertEqual(a['badRefs'],1)
    if fmt=='custom':self.assertIn('未找到直接依据',text)
   with self.assertRaises(ValueError):minutes.headings(dict(format='custom',template='无标题'))
 def test_owners(self):
  examples=[
   ('我负责周五提交报告。','李青','周五'),('请陈可周三提交验收清单。','陈可','周三'),
   ('赵明负责明天整理数据。','赵明','明天'),('需要跟进。','',''),
   ('由林晓负责下周二交付设备。','林晓','下周二'),('我会后天提交变更。','李青','后天'),
   ('已经提交报告。',None,None),('周五不用提交。',None,None),('请问谁来负责？',None,None),
   ('不建议本周提交。',None,None),('我不负责提交。',None,None),('无需安排新的检查。',None,None),
   ('周一尚未完成任务。',None,None),('如果通过就请陈可周三提交。',None,None),
   ('周三提交测试报告的计划已取消。',None,None),('不要安排周末交付。',None,None)]
  errs=[]
  for text,name,day in examples:
   found=[(x[2],x[3]) for x in facts(text,'李青') if x[0]=='待办']
   expected=[] if name is None else [(name,day)]
   if found!=expected:errs.append((text,found,expected))
  self.assertEqual(errs,[])
 def test_sources(self):
  with app.db() as c:
   c.execute("insert into meetings(id,title,status) values('f','北斗芯片验证','已整理')")
   nid=c.execute("insert into notes(title,body) values('北斗芯片验证','上次延期至周三')").lastrowid
   self.assertFalse(briefcase.context(c,'f')['docs'])
   briefcase.share(c,nid,True)
   self.assertEqual(briefcase.context(c,'f')['docs'][0]['id'],nid)
   briefcase.share(c,nid,False)
   self.assertFalse(briefcase.context(c,'f')['docs'])
   for mode in ('voice','ask','search','note','canvas','library','template'):
    self.assertTrue(briefcase.predictions(c,mode,'f'))
 def test_provider(self):
  from http.server import BaseHTTPRequestHandler,HTTPServer
  import threading,json
  requests=[]
  class Endpoint(BaseHTTPRequestHandler):
   def do_POST(self):
    requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
    self.send_response(200);self.end_headers()
    self.wfile.write(json.dumps({'choices':[{'message':{'content':'[1]'}}]}).encode())
  server=HTTPServer(('127.0.0.1',0),Endpoint)
  threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   with app.db() as c:
    cfg=engine.configure(c,dict(provider='compatible',model='test',endpoint='http://127.0.0.1:'+str(server.server_port)),False)
   self.assertEqual(engine.chat(cfg,'用原文编号','周五交付'),'[1]')
   self.assertEqual(requests[0]['model'],'test')
  finally:server.shutdown();server.server_close()
 def test_cloud_audio(self):
  from http.server import BaseHTTPRequestHandler,HTTPServer
  import threading
  received=[]
  class Endpoint(BaseHTTPRequestHandler):
   def do_POST(self):
    received.append((self.headers['Authorization'],self.rfile.read(int(self.headers['Content-Length']))))
    self.send_response(200);self.end_headers()
    self.wfile.write('{"text":"星岩样本"}'.encode())
  server=HTTPServer(('127.0.0.1',0),Endpoint)
  threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   opts=dict(cloudAudio=True,audioModel='test',audioURL='http://127.0.0.1:'+str(server.server_port)+'/audio/transcriptions',audioToken='input-only')
   with app.db() as c:
    with self.assertRaises(ValueError):engine.configure(c,opts,True)
    self.assertEqual(received,[])
    engine.configure(c,{**opts,'audioConsent':True},True)
    self.assertNotIn('input-only',str(engine.settings(c)))
    cfg=app.cloud_audio.private(c,engine.settings(c))
    self.assertEqual(app.cloud_audio.transcribe(app.np.zeros(16000,dtype='float32'),cfg),'星岩样本')
    self.assertEqual(received[0][0],'Bearer input-only')
    self.assertIn(b'RIFF',received[0][1])
    engine.configure(c,{'cloudAudio':False},True)
    self.assertFalse(c.execute("select * from audio_endpoint").fetchall())
  finally:server.shutdown();server.server_close()
