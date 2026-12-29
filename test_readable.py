import unittest, json
import readable
import app, engine
import test_harness
from unittest.mock import patch

class Reading(unittest.TestCase):
    setUp=test_harness.Flow.setUp
    def test_reading_tool(self):
        import harness_tools,harness
        self.assertIn('reading',harness.local_plan('manual','查看可读稿',[]))
        with app.db() as c:
            c.execute("insert or replace into reading_copy values(?,?,?)",('b',engine.snapshot(c,'b'),json.dumps([dict(id=self.new,text='整理稿')])) )
            hits=harness_tools.reading(c,'b','整理稿')
            self.assertEqual(hits[0]['line'],self.new)
            c.execute("update lines set text='修改' where id=?",(self.new,))
            self.assertFalse(harness_tools.reading(c,'b','整理稿'))
        self.assertFalse(readable.safe('我们昨天讨论之后决定批准这批物资采购。','我们昨天讨论之后决定暂缓这批物资采购。'))

    def test_guard(self):
        rows=[dict(id=1,text='我们暂定下周交付二十台样机。'),dict(id=2,text='不要把评审时间安排在明天上午。'),dict(id=3,text='呃，我们今天开始核对星河项目的交付清单')]
        reply={'1':'我们确认下周交付二十台样机。','2':'要把评审时间安排在明天上午。','3':'我们今天开始核对星河项目交付清单。'}
        out=readable.revise(rows,lambda *a:json.dumps(reply,ensure_ascii=False))
        self.assertEqual([x['method'] for x in out],['本机整理','本机整理','AI 整理'])
        self.assertTrue(out[1]['text'].startswith('不要'))
        self.assertFalse(readable.safe('周五交付25件','周五交付26件'))
        self.assertEqual(readable.revise(rows,lambda *a:'invalid')[0]['method'],'本机整理')
    def test_batch_recovery(self):
        rows=[dict(id=i,text='大家今天开始核对验收报告') for i in range(31)]
        calls=[]
        def model(prompt,data):
            batch=json.loads(data)
            calls.append(len(batch))
            if len(calls)==2:return 'invalid'
            return json.dumps({k:'大家今天，开始核对验收报告。' for k in batch})
        out=readable.revise(rows,model)
        self.assertEqual(calls,[14,14,3])
        self.assertEqual(len(out),31)
        self.assertEqual(out[14]['method'],'本机整理')
        self.assertEqual(out[-1]['method'],'AI 整理')
    def test_derived_only(self):
        with app.db() as c:
            cfg=app.agent.config(c)
            stamp=engine.snapshot(c,'b')+'/read'
            c.execute("insert or replace into reports values('b','已整理','',?)",(stamp,))
            old=c.execute("select count(*) from items").fetchone()[0]
        with patch.object(engine,'chat',return_value='{}'):
            readable.generate(app.agent,'b',stamp,cfg)
        with app.db() as c:
            self.assertTrue(readable.read(c,'b'))
            self.assertEqual(old,c.execute("select count(*) from items").fetchone()[0])
            self.assertEqual(engine.snapshot(c,'b'),stamp.split('/')[0])
            c.execute("update lines set text='改过' where m='b'")
            self.assertFalse(readable.read(c,'b'))
