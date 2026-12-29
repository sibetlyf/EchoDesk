import unittest, json
from unittest.mock import patch
import app, engine, harness, test_harness, reminders


class Workflow(unittest.TestCase):
    setUp=test_harness.Flow.setUp

    def test_delta_only(self):
        with app.db() as c:
            c.execute("delete from agent_runs")
            cfg=engine.settings(c)
            app.add_line('b','text',2,3,'大家好，谢谢。',connection=c)
            self.assertFalse(c.execute("select * from agent_runs").fetchall())
            line=app.add_line('b','text',4,5,'进度到百分之七十。',connection=c)
            rid=harness.submit(c,'b',cfg,'live',line=line)
            c.execute("update agent_runs set due=0")
        with patch.object(engine,'chat',side_effect=AssertionError()):
            harness.tick(app.agent,True)
        with app.db() as c:
            trace=json.loads(c.execute("select trace from agent_runs where id=?",(rid,)).fetchone()[0])
            self.assertEqual([t['name'] for t in trace],['progress'])
            self.assertEqual(trace[0]['runtime'],'DSH')

    def test_recall(self):
        with app.db() as c:
            cfg=engine.settings(c)
            lines=c.execute("select * from lines where m='b'").fetchall()
            c.execute("insert or replace into report_plan values('b','{}',?)",(f'[{self.new}]',))
        history,docs,memory=harness.prepare(app.agent,'b',lines,cfg)
        self.assertTrue(history)
        self.assertTrue(any('蓝色版本' in r for r in memory))
        self.assertIn(lines[0]['text'],memory)
        with patch.object(harness.dsh_bridge.LANES[False],'run',side_effect=AssertionError()):
            self.assertEqual(harness.prepare(app.agent,'b',lines,dict(cfg,recall=False)),([],[],[]))

    def test_review(self):
        with app.db() as c:
            engine.configure(c,dict(provider='rules',autoTasks=True),True)
            for text,name,expected in [('我负责提交北斗清单。','小林',True),('我负责提交项目报告吗？','小林',False),('我负责提交预算。','未识别',False)]:
                key=app.add_line('b','text',6,7,text,speaker=name,connection=c)
                states=[r[0] for r in c.execute("select state from items where line=?",(key,))]
                self.assertEqual('已确认' in states,expected,(text,states))
    def test_list(self):
        self.assertEqual(reminders.parse('明天提醒我办 1.买菜，2.提交报表，3.联系小林'),[('买菜','明天'),('提交报表','明天'),('联系小林','明天')])

    def test_policy_and_undo(self):
        with app.db() as c:
            engine.configure(c,dict(provider='rules',autoTasks=True,suggestOnly=True),True)
            app.add_line('b','text',6,7,'我负责提交评审记录。明天下午三点召开产品周会。',speaker='小林',connection=c)
            self.assertFalse(c.execute("select 1 from calendar").fetchone())
            self.assertFalse(c.execute("select 1 from items where state='已确认'").fetchone())
            engine.configure(c,dict(provider='rules',suggestOnly=False),True)
            line=app.add_line('b','text',8,9,'我负责提交项目清单。',speaker='小林',connection=c)
            key=c.execute("select id from signal_cards where kind='自动确认' and line=?",(line,)).fetchone()[0]
        with app.app.test_request_context('/api/signals/'+str(key),method='POST',json=dict(op='undoAuto')):
            self.assertTrue(app.signal_action(key).get_json()['ok'])
            with self.assertRaises(ValueError):app.signal_action(key)
        with app.db() as c:
            self.assertEqual(c.execute("select state from items where line=? and kind='待办'",(line,)).fetchone()[0],'待核对')
