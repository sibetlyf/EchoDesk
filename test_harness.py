from pathlib import Path
from unittest.mock import patch,Mock
import json,time,tempfile,unittest
import numpy as np
import app,callwatch,default_audio,engine,harness,harness_tools,providers


class Flow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        local=patch.multiple(app,DB=Path(tmp.name)/'data.db',DATA=Path(tmp.name))
        local.start()
        self.addCleanup(local.stop)
        app.init()
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('a','北斗图纸','已整理'),('b','北斗图纸','录制中')")
            self.old=app.add_line('a','text',0,1,'北斗图纸使用蓝色版本。',speaker='李',connection=c)
            self.new=app.add_line('b','text',0,1,'对照上次北斗图纸，周五我负责提交记录。',speaker='王',connection=c)
            harness.handle(c,'a',dict(op='pin',line=self.old))

    def start(self,model=False):
        with app.db() as c:
            cfg=engine.configure(c,dict(provider='compatible',model='test',endpoint='http://127.0.0.1:8901',planModel=model),True)
            return harness.submit(c,'b',cfg,goal='核对上次北斗图纸与进度')

    def view(self,rid):
        with app.db() as c:return harness.handle(c,'b',dict(id=rid))['current']

    def test_dsh_dispatch(self):
        with app.db() as c:
            rid=harness.submit(c,'b',engine.settings(c),goal='发言人 预约 代答 交接')
        harness.tick(app.agent,False)
        steps=self.view(rid)['steps']
        self.assertEqual([x['label'] for x in steps[:4]],['发言人核对','入会安排','代答与提问状态','跨会任务变更'])
        self.assertEqual({x['runtime'] for x in steps},{'DSH'})
        self.assertIn('王',str(steps[0]['refs']))

    def test_dsh_crash_after_dispatch(self):
        from dsh_bridge import LANES,Worker
        w=Worker()
        self.addCleanup(w.close)
        real=harness_tools.execute
        calls=[]
        def interrupt(*args):
            calls.append(args[3])
            if len(calls)==1:
                w.process.kill()
                w.process.wait(timeout=3)
            return real(*args)
        rid=self.start()
        with patch.dict(LANES,{False:w}),patch.object(harness_tools,'execute',side_effect=interrupt):
            with self.assertLogs(level='WARNING'):
                harness.tick(app.agent,False)
        self.assertEqual(len(set(calls)),len(calls))
        data=self.view(rid)
        self.assertEqual(data['phase'],'已完成')
        self.assertEqual({s['runtime'] for s in data['steps']},{'DSH','本机兜底'})

    def test_approval(self):
        rid=self.start()
        harness.tick(app.agent,False)
        data=self.view(rid)
        self.assertEqual(data['phase'],'已完成')
        self.assertIn('蓝色',str(data))
        with app.db() as c:
            d=dict(id=rid,op='save',proof=data['proof'])
            with self.assertRaises(ValueError):harness.handle(c,'b',dict(d,proof='fake'))
            a=harness.handle(c,'b',d)
            self.assertEqual(harness.handle(c,'b',d),a)
            self.assertEqual(c.execute('select count(*) from notes').fetchone()[0],1)

    def test_revocation(self):
        rid=self.start()
        harness.tick(app.agent,False)
        with app.db() as c:
            c.execute("update lines set text='改为黄色' where id=?",(self.old,))
            self.assertFalse(c.execute('select * from agent_pins').fetchone())
        data=self.view(rid)
        self.assertTrue(data['stale'])
        self.assertNotIn('蓝色',str(data))
        with app.db() as c:
            with self.assertRaises(ValueError):harness.handle(c,'b',dict(id=rid,op='save',proof=data['proof']))

    def test_tool_loop(self):
        rid=self.start(True)
        choices=['memory','actions','finish']
        def model(*args,**kwargs):
            self.assertNotIn('蓝色',args[2])
            self.assertNotIn('shell',kwargs['tools'])
            return json.dumps(dict(tool=choices.pop(0),query='北斗图纸'))
        with patch.object(engine,'chat',side_effect=model):
            harness.tick(app.agent,False)
        self.assertEqual([x['label'] for x in self.view(rid)['steps']],['长期记忆','任务与决议'])
        self.assertFalse(choices)

    def test_recovery_and_unknown(self):
        rid=self.start(True)
        def crash(*a,**kw):raise KeyboardInterrupt()
        with patch.object(engine,'chat',side_effect=['{"tool":"actions"}',KeyboardInterrupt()]):
            with self.assertRaises(KeyboardInterrupt):harness.tick(app.agent,False)
        with app.db() as c:harness.setup(c)
        with patch.object(engine,'chat',return_value='{"tool":"shell"}'):
            harness.tick(app.agent,False)
        data=self.view(rid)
        self.assertEqual(data['phase'],'已完成')
        self.assertEqual(len([x for x in data['steps'] if x['label']=='任务与决议']),1)
        self.assertIn('本机接管',str(data))

    def test_cancel_inflight(self):
        rid=self.start(True)
        def model(*a,**kw):
            with app.db() as c:harness.stop(c,'b')
            return '{"tool":"memory"}'
        with patch.object(engine,'chat',side_effect=model):
            harness.tick(app.agent,False)
        self.assertEqual(self.view(rid)['phase'],'已取消')
        self.assertFalse(self.view(rid)['steps'])

    def test_live_budget(self):
        with app.db() as c:
            cfg=engine.settings(c)
            for i in range(100):harness.submit(c,'b',cfg,'live')
            self.assertEqual(c.execute('select count(*) from agent_runs').fetchone()[0],1)
            c.execute('update agent_runs set due=0')
        t=time.monotonic()
        with patch.object(engine,'chat',side_effect=AssertionError()):harness.tick(app.agent,True)
        self.assertLess(time.monotonic()-t,4)
        self.assertEqual(self.view(1)['phase'],'已完成')

    def test_provider_calls(self):
        for mode,obj in [
          ('chat',dict(choices=[dict(message=dict(tool_calls=[dict(function=dict(name='actions',arguments='{}'))]))])),
          ('responses',dict(output=[dict(type='function_call',name='actions',arguments='{}')])),
          ('anthropic',dict(content=[dict(type='tool_use',name='actions',input={})]))]:
            self.assertEqual(json.loads(providers.selected(mode,obj))['tool'],'actions')
            self.assertEqual(len(providers.functions(mode,dict(actions='任务'))),2)

    def test_device_change(self):
        with patch.object(default_audio,'default_endpoint') as src:
            one,two=Mock(id='one'),Mock(id='two')
            for device in (one,two):
                device.recorder.return_value=Mock(__enter__=Mock(),__exit__=Mock())
                device.recorder.return_value.record.return_value=np.ones((4800,2))
            src.side_effect=[one,two]
            follow=default_audio.Follow('system')
            self.assertEqual(len(follow.read(4800)),19200)
            follow.next_check=0
            follow.read(4800)
            self.assertTrue(follow.changed)
            one.recorder.return_value.__exit__.assert_called_once()
            self.assertEqual(follow.identifier,'two')
            follow.close()

    def test_process_without_exe_access(self):
        processes=[Mock(pid=900000+i,info=dict(name=name,exe=None)) for i,name in
                   enumerate(['WeMeet.exe','Feishu.exe','DingTalk.exe','CloudVideo.exe'])]
        with patch.object(callwatch.psutil,'process_iter',return_value=processes):
            self.assertEqual(set(callwatch.desktop()),{'wemeet','feishu','dingtalk','cloudvideo'})
        self.assertIsNone(callwatch.process_key('notwemeet.exe','')[1])
