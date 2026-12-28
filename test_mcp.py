import json,unittest
from unittest.mock import patch,Mock
import numpy as np
import app,engine,harness,dsh_bridge,cloud_audio
import test_harness

class Execution(unittest.TestCase):
    setUp=test_harness.Flow.setUp
    def action(self,name):
        with app.db() as c:
            c.execute("delete from items where line=?",(self.new,))
            c.execute("insert into items(line,kind,text,owner) values(?,'待办','核对图纸','王')",(self.new,))
            c.execute("insert into signal_cards(mid,line,kind,label,value) values('b',?,'日程建议','复盘','2099-04-05T10:00:00')",(self.new,))
            rid=harness.submit(c,'b',engine.settings(c),goal='日程 任务')
        harness.tick(app.agent,False)
        with app.db() as c:cur=harness.handle(c,'b',dict(id=rid))['current']
        choice=next(x for x in cur['choices'] if x['tool']==name)
        return dict(id=rid,op='approve',proof=cur['proof'],choice=choice,confirmed=True)
    def approve(self,d):
        with app.app.test_request_context('/api/harness/b',method='POST',json=d):
            return app.harness_api('b').get_json()
    def test_task(self):
        d=self.action('approve_task')
        with self.assertRaises(ValueError):self.approve(dict(d,confirmed=False))
        with self.assertRaises(ValueError):self.approve(dict(d,choice=dict(d['choice'],text='替换')))
        self.approve(d)
        with self.assertRaises(ValueError):self.approve(d)
        with app.db() as c:
            self.assertEqual(c.execute("select state from items where line=?",(self.new,)).fetchone()[0],'已确认')
    def test_event(self):
        d=self.action('add_event')
        self.approve(d)
        with self.assertRaises(ValueError):self.approve(d)
        with app.db() as c:
            self.assertEqual(c.execute("select count(*) from calendar where title='复盘' and auto=0").fetchone()[0],1)
    def test_revoked(self):
        d=self.action('add_event')
        with app.db() as c:c.execute("insert into agent_pauses values('b')")
        with self.assertRaises(ValueError):self.approve(d)
    def test_fail_closed(self):
        callback=Mock()
        with patch.object(dsh_bridge.WRITERS['write_selection'],'start',side_effect=dsh_bridge.Unavailable):
            with self.assertRaises(ValueError):dsh_bridge.authorized('write_selection',callback)
        callback.assert_not_called()
    def test_join(self):
        with app.db() as c:
            c.execute("update meetings set status='准备中' where id='b'")
            key=c.execute("insert into calendar(title,due,url,state,auto,mid) values('会','2099-04-01','https://meeting.tencent.com/dm/abc','正在打开',1,'b')").lastrowid
        with patch.object(app.auto_join,'start') as launch,patch.object(app.auto_join,'supported',return_value=True):
            app.dispatch_join(key,'https://meeting.tencent.com/dm/abc')
            launch.assert_called_once()
            with app.db() as c:c.execute("update calendar set auto=0 where id=?",(key,))
            with self.assertRaises(ValueError):app.dispatch_join(key,'https://meeting.tencent.com/dm/abc')
            launch.assert_called_once()
    def test_default_mic(self):
        import desktop_voice as dv
        with patch.object(dv.pa,'PyAudio') as pa,patch.object(dv.user,'GetAsyncKeyState',return_value=0):
            audio=pa.return_value.__enter__.return_value
            audio.get_default_input_device_info.return_value=dict(index=3,maxInputChannels=1,defaultSampleRate=16000)
            dv.capture(32,dict(mic='default'),lambda:False)
            audio.get_default_input_device_info.assert_called_once()
            self.assertEqual(audio.open.call_args.kwargs['input_device_index'],3)

    def test_wss(self):
        sock=Mock()
        def events():
            tid=json.loads(sock.send.call_args.args[0])['header']['task_id']
            for event,end in [('task-started',None),('result-generated',None),('result-generated',1000),('task-finished',None)]:
                yield json.dumps(dict(header=dict(event=event,task_id=tid),payload=dict(output=dict(sentence=dict(begin_time=0,end_time=end,text='定稿' if end else '临时')))))
        sock.recv.side_effect=events()
        with patch('websocket.create_connection',return_value=sock):
            self.assertEqual(cloud_audio.transcribe(np.zeros(16000),dict(audioURL='wss://dashscope.aliyuncs.com/api-ws/v1/inference',audioModel='paraformer-realtime-v2',cloudAudio=True,audioConsent=True,_audioToken='test',dictionary='')),'定稿')
        self.assertEqual(sock.send_binary.call_count,10)
        self.assertEqual([json.loads(c.args[0])['header']['action'] for c in sock.send.call_args_list],['run-task','finish-task'])
        self.assertFalse(cloud_audio.aliyun('wss://dashscope.aliyuncs.com.invalid/api-ws/v1/inference'))
