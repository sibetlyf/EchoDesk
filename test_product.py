import os,unittest,tempfile,io,re,threading,time,queue
from unittest.mock import patch,Mock
from pathlib import Path
from types import SimpleNamespace
import app,engine,office,copilot,surfaces,minutes
from analysis_engine import facts
import personal_voice as pv
import numpy as np

class Workflow(unittest.TestCase):
 def setUp(self):
    temp=tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    db=patch.multiple(app,DATA=Path(temp.name),DB=Path(temp.name)/'test.db')
    db.start();self.addCleanup(db.stop);app.init()
    self.cap=SimpleNamespace(mid='m',selected={'system':0},paused=threading.Event(),stop=threading.Event(),network_hold=False,
       recovering={},levels={},partial={},work=queue.Queue())
    self.bot=copilot.Assistant(app.db,lambda:self.cap)
    with app.db() as c:
        c.execute("insert into meetings(id,title,status) values('m','产品周会','录制中'),('last','上次会议','已整理')")
        app.add_line('last','mic',0,10,'新版本决定周五发布。',connection=c)
        c.execute("insert into personal(id,ref) values(1,?)",(b'fixture',))
    self.auth=dict(mid='m',alias='小林',question='新版本什么时候发布',answer='新版本周五发布。',route='test',consent=True)
 def arm(self):
    with patch.object(pv,'routes',return_value=[dict(id='test')]),patch.object(pv,'synth',return_value=b'wav'),patch.object(copilot,'verify'):
        self.bot.preview=('fixture','这是智能助手，'+self.auth['answer'],b'wav',time.monotonic()+60)
        self.bot.arm(dict(self.auth,preview='fixture'))
 def ask(self,q='小林，新版本什么时候发布？',lag=0):
    key=app.add_line('m','system',0,16000,q)
    self.bot.run('m',key,time.monotonic()-lag,self.bot.serial)
    return key
 def job(self,key):
    with app.db() as c:return dict(c.execute('select * from live_jobs where line=?',(key,)).fetchone())
 def test_history(self):
    row=self.job(self.ask())
    self.assertIn('周五',row['answer']);self.assertIn('上次会议',row['source']);self.assertEqual(row['phase'],'草稿')
 def test_deadline(self):
    self.arm();self.assertEqual(self.job(self.ask(lag=9))['phase'],'草稿')
    self.assertEqual(self.job(self.ask('小周，新版本什么时候发布？'))['phase'],'草稿')
    self.assertEqual(self.job(self.ask('小林，你同意付款吗？'))['phase'],'草稿')
 def test_interrupt(self):
    with patch.object(pv,'output') as output:
        self.arm();k=self.ask();self.cap.paused.set()
        time.sleep(.36);self.assertEqual(self.job(k)['phase'],'已取消');output.assert_not_called()
 def test_once(self):
    with patch.object(pv,'output') as output:
        self.arm();k=self.ask()
        self.assertEqual(self.job(k)['phase'],'待播')
        time.sleep(3.5);self.assertEqual(self.job(k)['phase'],'已输出')
        self.bot.run('m',k,time.monotonic(),self.bot.serial)
        self.assertEqual(self.job(self.ask())['phase'],'草稿')
        output.assert_called_once()
 def test_revoke(self):
    with patch.object(pv,'output') as output:
        self.arm();k=self.ask();self.bot.cancel();time.sleep(.35)
        self.assertEqual(self.job(k)['phase'],'已取消');output.assert_not_called()
 def test_voice_guard(self):
    with self.assertRaises(ValueError):copilot.validate_text('小林','新版本什么时候发布','我同意支付合同款')
    with self.assertRaises(ValueError):pv.enroll(None,b'',None)
    with self.assertRaises(ValueError):pv.enroll(None,pv.encode(np.zeros(96000),24000),'own-local')
    with patch('speech.transcribe',return_value='周六'):
        with self.assertRaises(ValueError):copilot.verify('周五',pv.encode(np.zeros(96000),24000))
 def test_grounding(self):
    for i in range(42):app.add_line('m','file',i,i+1,'本次发言编号'+str(i))
    d=surfaces.build(app.db,'m','',32)
    self.assertEqual(d['shown'],10)
    k=list(d['packets'][-1]['updateDataModel']['value']['facts'])[0]
    with self.assertRaises(ValueError),app.db() as c:surfaces.apply(c,dict(surface=d['surface'],intent='task',line=1))
    with app.db() as c:surfaces.apply(c,dict(surface=d['surface'],intent='star',line=k))
    app.add_line('m','system',44,45,'发生更正')
    with self.assertRaises(ValueError),app.db() as c:surfaces.apply(c,dict(surface=d['surface'],intent='task',line=k))
 def test_ui_plan(self):
    key=app.add_line('m','system',0,1,'决定周五交付。')
    for malicious in [{'type':'Script'},{'type':'Row','children':[key,key]},{'type':'Tabs','children':[1]}]:
        with self.assertRaises(ValueError):surfaces.compile_tree(malicious,{key})
    nodes,used=surfaces.compile_tree({'type':'Tabs','children':[{'type':'Column','title':'验收','children':[key,{'type':'Slider'},{'type':'CheckBox','title':'已检查'}]}]},{key})
    self.assertEqual(used,{key});self.assertIn('collect',str(nodes))
 def test_office(self):
    body='## 本周进度\n上周完成设计，等待测试。\n\n| 负责人 | 任务 |\n| --- | --- |\n| 林川 | 测试报告 |\n| =1+1 | 未执行 |'
    for ext in ['docx','xlsx','pptx','md']:
        data=office.export('项目周会',body,ext)
        restored=office.read('document.'+ext,data)
        self.assertIn('测试报告',restored);self.assertIn('本周进度',restored);self.assertIn('=1+1',restored)
        if ext!='pptx':self.assertIn('| 负责人 |',restored)
        if ext=='xlsx':
            import openpyxl
            cells=[v for r in openpyxl.load_workbook(io.BytesIO(data)).active for v in r if v.value=='=1+1']
            self.assertEqual(cells[0].data_type,'s')
 def test_web(self):
    data=office.read('a.html','<script>危险</script><h2>会议</h2><table><tr><td>部门</td></tr><tr><td>市场</td></tr></table>'.encode())
    self.assertNotIn('危险',data);self.assertIn('## 会议',data);self.assertIn('| 市场 |',data)
    self.assertIn('| 乙 |',office.read('a.csv','甲\n乙'.encode('utf-8-sig')))
    with self.assertRaises(ValueError):office.read('a.exe',b'not supported')
    self.assertIn('Hello',office.read('a.rtf',br'{\rtf1\ansi Hello}'))

 def test_multi_owner_and_template(self):
    text='陈可负责周五提交报告，方圆负责下周二整理数据。'
    assignments=[(owner,due) for k,_,owner,due in facts(text) if k=='待办']
    self.assertEqual(assignments,[('陈可','周五'),('方圆','下周二')])
    for q in ['是否批准合同','能否负责周五提交','尚无决定。','这份报告周五完成了吗。','未达成一致。']:
        self.assertFalse([k for k,*_ in facts(q) if k in ('待办','决议')])
    with app.db() as c:
        app.add_line('m','mic',0,16000,text,speaker='陈可',connection=c)
        app.add_line('m','mic',16000,32000,'我负责提交报告，期限从周五改到下周一。',speaker='陈可',connection=c)
        app.add_line('m','mic',32000,48000,'已经决定启动测试。',speaker='陈可',connection=c)
        rows=c.execute("select * from lines where m='m'").fetchall()
        cfg=dict(format='custom',template="## 决策\n## 任务\n| 负责人 | 截止日期 | 任务 | 依据 |\n|---|---|---|---|\n## 风险\n表格")
        body,_=minutes.assemble(c,'m',rows,cfg,'',[])
        self.assertIn('## 决策\n\n- [',body)
        self.assertIn('## 任务\n\n| 负责人 | 截止日期 | 任务 | 依据 |',body)
        self.assertIn('| 陈可 | 下周一 |',body)
        self.assertEqual(body.count('| 陈可 |'),1)
        self.assertIn('## 风险\n\n| 原文 | 发言人 | 内容 |',body)

 def test_signal_bus(self):
    import radar,briefcase,statistics
    from datetime import datetime,timedelta
    import assistant_tools
    with app.db() as c:
        nid=c.execute("insert into notes(title,body) values('星河交付方案','星河测试')").lastrowid
        briefcase.share(c,nid,True)
        task=app.add_line('m','system',0,1,'我负责周五提交星河测试报告。',speaker='陈可',connection=c)
        item=c.execute("select * from items where line=? and kind='待办'",(task,)).fetchone()
        app.add_line('m','system',1,2,'参考之前的《星河交付方案》，星河测试报告目前进度百分之七十。',speaker='陈可',connection=c)
        for i in range(2):app.add_line('m','system',3,4,'我们明天下午三点开星河评审会。',connection=c)
        app.add_line('m','system',4,5,'要不明天下午三点开产品例会？',connection=c)
        cards=radar.cards(c,'m')
        self.assertIn(nid,[s['note'] for s in cards])
        self.assertIn((item['id'],'70%'),[(s['target'],s['value']) for s in cards])
        self.assertIn('日程建议',[s['kind'] for s in cards])
        calendar=c.execute("select * from calendar").fetchall()
        self.assertEqual(len(calendar),1)
        self.assertEqual(calendar[0]['state'],'会议提及')
        self.assertEqual(calendar[0]['auto'],0)
        self.assertTrue(calendar[0]['due'].endswith('T15:00:00'))
        briefcase.share(c,nid,False)
        self.assertNotIn(nid,[s['note'] for s in radar.cards(c,'m')])
        timer=[]
        for i in range(50):
            start=time.perf_counter()
            app.add_line('m','system',10+i,11+i,'参考之前的星河交付方案，星河测试报告进度达到70%。明天下午3点星河评审会。',speaker='陈可',connection=c)
            timer.append((time.perf_counter()-start)*1000)
        print('router p50/p95 ms for 50 synthetic lines',round(statistics.median(timer),3),round(sorted(timer)[47],3),flush=True)
        self.assertEqual(c.execute("select count(*) from calendar").fetchone()[0],1)
    launch=Mock()
    assistant_tools.tick(app.db,launch,datetime.fromisoformat(calendar[0]['due'])+timedelta(seconds=1))
    launch.assert_not_called()
 def test_date(self):
    import radar
    from datetime import datetime
    now=datetime(2026,12,28,10)
    for text,expected in [('下周一下午两点半评审会','2027-01-04T14:30:00'),('明早评审会',None),('本周三14:30例会','2026-12-30T14:30:00'),('周五三点开会',None),('明天或者后天三点开会',None),('今天上午九点开会',None)]:
        self.assertEqual(radar.when(text,now),expected)
    self.assertEqual(radar.progress('预计完成90%'),'')

 def test_preview_matches_authorized_audio(self):
    with patch.object(pv,'synth',side_effect=[b'bad',b'pass']),patch('speech.model_store.ready',return_value=True),patch('copilot.verify',side_effect=[ValueError(),None,None]),patch.object(pv,'routes',return_value=[dict(id='test')]):
        token,clip=self.bot.sample(self.auth['answer'])
        self.assertEqual(clip,b'pass')
        self.assertTrue(token)
        self.bot.arm(dict(self.auth,preview=token))
        self.assertEqual(self.bot.grant['wav'],clip)
        with self.assertRaises(ValueError):self.bot.arm(dict(self.auth,preview=token))
    with patch.object(pv,'synth',return_value=b'bad'),patch('speech.model_store.ready',return_value=True),patch('copilot.verify',side_effect=ValueError()),patch.object(pv,'routes',return_value=[dict(id='test')]):
        token,clip=self.bot.sample(self.auth['answer'])
        self.assertFalse(token)
        with self.assertRaises(ValueError):self.bot.arm(dict(self.auth,preview=token))
