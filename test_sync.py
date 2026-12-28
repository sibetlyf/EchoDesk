"""Regression tests for long calls, citations, corrections and calendar operations."""
import time, tempfile, unittest
from unittest.mock import patch
from pathlib import Path
from datetime import datetime, timedelta
import app, briefcase, copilot, passages, radar, review

class Sync(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.multiple(app, DATA=Path(tmp.name), DB=Path(tmp.name)/'new.db')
        env.start()
        self.addCleanup(env.stop)
        app.init()
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('m','项目周会','录制中'), ('prev','原始会议','已整理')")
        self.client=app.app.test_client()

    def state(self, cursor='', mid='m'):
        r=self.client.get('/api/state',query_string=dict(id=mid,since=cursor),
            base_url=f'http://127.0.0.1:{app.PORT}',headers={'X-Session':app.TOKEN})
        self.assertEqual(r.status_code,200,r.data[:150])
        return r.json

    def add(self,text,start=0):
        return app.add_line('m','system',start,start+16000,text,speaker='小陈')

    def test_delta(self):
        key=self.add('我负责下周提交验收报告。',32000)
        old=self.state()['cursor']
        self.assertFalse(set(self.state(old)) & {'lines','newLines','notes','items','signals'})
        self.assertEqual(self.state(old,'prev')['lines'],[])
        self.assertEqual(self.state(old+'0.bad')['lines'][0]['id'],key)
        late=self.add('会议开始。')
        patch=self.state(old)
        self.assertEqual([x['id'] for x in patch['newLines']],[late])
        with app.db() as c:
            c.execute("update lines set speaker='小宋' where id=?",(key,))
        full=self.state(patch['cursor'])
        self.assertEqual(full['lines'][1]['speaker'],'小宋')
        self.assertIn('items',full)
        with app.db() as c:
            c.execute("delete from lines where id=?",(late,))
        self.assertEqual(len(self.state(full['cursor'])['lines']),1)

    def test_workspace_to_harness(self):
        import vault,harness_tools
        from pathlib import Path
        base=Path(app.DATA)/'workspace'
        q='北斗增压阀验收条件'
        with app.db() as c:
            nid=c.execute("insert into notes(title,body) values('视频摘录','北斗增压阀验收条件为气密性达标。')").lastrowid
            self.assertFalse(harness_tools.knowledge(c,'m',q))
            briefcase.share(c,nid,True)
            self.assertEqual(harness_tools.knowledge(c,'m',q)[0]['note'],nid)
        vault.reconcile(app.db,base/'Markdown')
        path=next((base/'Markdown').glob('视频摘录*.md'))
        path.write_text('北斗增压阀验收条件调整为双重密封。',encoding='utf8')
        pending=vault.reconcile(app.db,base/'Markdown',True)
        vault.reconcile(app.db,base/'Markdown',True,dict(pending[0],choice='disk'))
        with app.db() as c:
            hit=harness_tools.knowledge(c,'m',q)[0]
            self.assertIn('双重密封',hit['text'])
            self.assertEqual(hit['version'],2)
            briefcase.share(c,nid,False)
            self.assertFalse(harness_tools.knowledge(c,'m',q))

    def test_source_lifecycle(self):
        q='上次文档提到的北斗增压阀验收条件是什么？'
        body='星河工程交付清单\n'*530+'北斗增压阀验收条件为气密性达标。'
        with app.db() as c:
            key=c.execute("insert into notes(title,body) values('附件三',?)",(body,)).lastrowid
            self.assertFalse(passages.find(c,q))
            briefcase.share(c,key,True)
            briefcase.share(c,key,True)
        app.init()
        line=self.add(q)
        bot=copilot.Assistant(app.db,lambda:None)
        bot.run('m',line,time.monotonic(),bot.serial)
        state=self.state()
        self.assertIn('气密性',state['signals'][0]['value'])
        self.assertEqual(state['suggestions'][0]['note'],key)
        with app.db() as c:
            c.execute("update notes set body='火星发动机温度阈值' where id=?",(key,))
            self.assertFalse(passages.find(c,q))
            self.assertEqual(passages.find(c,'火星发动机')[0]['id'],key)
        patch=self.state(state['cursor'])
        self.assertFalse(patch['signals'])
        self.assertFalse(patch['suggestions'])
        with app.db() as c:
            briefcase.share(c,key,False)
            self.assertFalse(passages.find(c,'发动机'))
            briefcase.share(c,key,True)
            c.execute('delete from notes where id=?',(key,))
            self.assertFalse(passages.find(c,'发动机'))
            c.execute("insert into published_search(published_search,rank) values('integrity-check',1)")

    def test_unrelated_assignment(self):
        with app.db() as c:
            text='我负责周五提交报价单给采购。'
            nid=c.execute("insert into notes(title,body) values('上次纪要',?)",(text,)).lastrowid
            briefcase.share(c,nid,True)
            app.add_line('prev','file',0,16000,text,connection=c)
            question=dict(text='谁负责周五提交星河测试报告？',m='m',id=100)
            self.assertIsNone(copilot.plan(c,question)[2])
            self.assertIsNone(copilot.plan(c,question)[3])
        self.add('我负责周五提交星河测试报告。')
        self.assertFalse(self.state()['signals'])

    def test_calendar_revision(self):
        self.add('明天下午三点开星河评审会。')
        self.add('星河评审会改到下午四点。',16000)
        card=self.state()['signals'][0]
        self.assertEqual(card['kind'],'改期建议')
        self.assertTrue(card['value'].endswith('16:00:00'),card)
        with app.db() as c:
            due=card['value']
            origin=c.execute('select * from calendar').fetchone()
            self.assertEqual(origin['due'],card['original_due'])
            other=c.execute("""insert into calendar(title,due,url,state,auto,mid)
              values('发布会',?,'','已计划',0,'prev')""",((datetime.fromisoformat(due)+timedelta(minutes=15)).isoformat(),)).lastrowid
            with self.assertRaisesRegex(ValueError,'半小时'):radar.approve_change(c,card['id'],due)
            c.execute('delete from calendar where id=?',(other,))
            radar.approve_change(c,card['id'],due)
            with self.assertRaises(ValueError):radar.approve_change(c,card['id'],due)
            self.assertEqual(c.execute('select due from calendar where id=?',(origin['id'],)).fetchone()[0],due)
        self.add('星河评审会取消。',32000)
        card=self.state()['signals'][0]
        self.assertEqual(card['kind'],'取消建议')
        with app.db() as c:
            radar.approve_change(c,card['id'],None)
            self.assertEqual([tuple(x) for x in c.execute('select id,state,auto from calendar')],[(origin['id'],'已取消',0)])
            self.assertFalse(radar.cards(c,'m'))

    def test_progress_guard(self):
        for text in ['已完成70%', '已完成了百分之七十','目前进度为70％']:
            self.assertEqual(radar.progress(text),'70%')
        for text in ['预计完成90%', '已完成百分之七十点五', '已完成70.5%', '已完成110%', '进度从40%到50%', '还没达到70%']:
            self.assertFalse(radar.progress(text),text)
        self.add('明天下午三点开星河评审会。')
        self.add('星河评审会不要取消，照常进行。',16000)
        self.assertEqual([x['kind'] for x in self.state()['signals']],['日程'])

    def test_ambiguous(self):
        self.add('明天下午三点开星河评审会。')
        self.add('后天下午三点开星河评审会。',16000)
        self.add('星河评审会取消。',32000)
        self.assertEqual(self.state()['signals'][0]['kind'],'变更待核对')

    def test_reconcile(self):
        key=self.add('我负责周五提交星河测试报告。')
        self.add('今天我们一起核对各项具体的项目工作。'*90,16000)
        self.add('同意验收。',32000)
        with app.db() as c:
            row=c.execute("select id from items where line=? and kind='待办'",(key,)).fetchone()
            c.execute("update items set state='已确认' where id=?",tuple(row))
            old=[dict(r) for r in c.execute("select * from lines order by start")]
            proposed=[dict(r,start=r['start']+100,evidence='') for r in old]
            def apply(force=False):return review.reconcile(c,'m',old,proposed,app.add_line,force)
            proposed[-1]['text']='不同意验收。'
            self.assertFalse(apply()[0])
            proposed[-1]['text']='同意验收。'
            proposed[0]['speaker']='小王'
            self.assertFalse(apply(True)[0])
            proposed[0]['speaker']='小陈'
            self.assertTrue(apply()[0])
            self.assertEqual(c.execute("select state from items where id=?",tuple(row)).fetchone()[0],'已确认')
            self.assertEqual(c.execute("select start from lines where id=?",(key,)).fetchone()[0],100)

if __name__=='__main__':unittest.main()
