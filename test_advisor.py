"""Grounding, policy changes and the one-use speech decision are separate checks."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import tempfile,threading,queue,unittest,time
import app,engine,copilot,briefcase,reply_context,personal_voice

class Advisor(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env=patch.multiple(app,DATA=Path(folder.name),DB=Path(folder.name)/'fixture.db')
        env.start();self.addCleanup(env.stop)
        app.init()
        with app.db() as c:
            engine.configure(c,dict(provider='rules'),True)
            c.execute("insert into meetings(id,title,status) values('past','旧发布会','已整理'), ('now','今天','录制中')")
            c.execute("insert into personal(id,ref) values(1,?)",(b'test',))
            c.execute("insert into voices(name,space,vector) values('周宁',?,?)",(app.SPACE,b'test'))
        self.cap=SimpleNamespace(mid='now',selected={'system':0},paused=threading.Event(),stop=threading.Event(),
            recovering={},network_hold=False,levels={},partial={},work=queue.Queue())
        self.bot=copilot.Assistant(app.db,lambda:self.cap)
        self.clock=0
    def add(self,text,m='now',track='system',speaker='周宁',score=None):
        self.clock+=36000
        k=app.add_line(m,track,self.clock,self.clock+32000,text,speaker=speaker)
        if score is not None:
            with app.db() as c:c.execute("update lines set score=? where id=?",(score,k))
        return k
    def read(self,line):
        with app.db() as c:
            rows=app.rows(c,"select j.*,g.note,g.ref from live_jobs j left join grounding g on j.line=g.line where j.line=?",(line,))
            return copilot.reply_context.present(c,rows)[0] if rows else None
    def ask(self,q='小林，星河版本什么时候发布？',**kw):
        k=self.add(q,**kw)
        self.bot.run('now',k,time.monotonic(),self.bot.serial)
        return self.read(k)
    def arm(self,asker=''):
        with patch.object(personal_voice,'routes',return_value=[dict(id='test')]),patch('copilot.verify'):
            self.bot.preview=('token','这是智能助手，星河版本周五发布',b'clip',time.monotonic()+180)
            self.bot.arm(dict(mid='now',route='test',alias='小林',question='星河版本什么时候发布',answer='星河版本周五发布',
                         asker=asker,consent=True,preview='token'))
    def test_original(self):
        key=self.add('星河版本决定周五发布。','past')
        with app.db() as c:
            c.executemany("insert into lines(m,track,text,start,stop) values('past','system',?,?,?)",
                          [('无关讨论'+str(i),i,i+1) for i in range(1600)])
        self.assertEqual(self.ask()['ref'],key)
        with app.db() as c:
            c.execute("update lines set text='另一个产品。' where id=?",(key,))
            c.execute("insert into reply_search(reply_search,rank) values('integrity-check',1)")
        self.assertEqual(self.ask()['mode'],'待核对')
    def test_conflict(self):
        first=self.add('星河版本确定周三发布。','past')
        newer=self.add('星河版本决定周五发布。')
        self.arm()
        d=self.ask()
        self.assertEqual((d['ref'],d['other'],d['mode'],d['phase']),(newer,first,'冲突','草稿'))
        self.assertIsNone(self.bot.info())
        with app.db() as c:c.execute("delete from lines where id=?",(first,))
        self.assertIsNone(self.read(d['line']))
    def test_source_changed(self):
        ref=self.add('星河版本确定周五发布。','past')
        self.arm()
        with patch.object(personal_voice,'output') as played:
            j=self.ask()
            self.assertEqual(j['phase'],'待播')
            with app.db() as c:c.execute("update lines set text='星河版本周四发布。' where id=?",(ref,))
            time.sleep(3.4)
            played.assert_not_called()
            self.assertIn('依据有变',self.read(j['line'])['reason'])
    def test_control(self):
        first=self.add('星河版本确定周五发布。','past')
        self.arm('周宁')
        j=self.ask(score=.91,track='text')
        self.assertEqual(j['phase'],'草稿')
        self.assertEqual(self.bot.info()['asker'],'周宁')
        self.assertIn('声纹未匹配',self.ask(score=.97,speaker='其他人')['reason'])
        self.assertIsNone(self.bot.info())
        self.arm('周宁')
        self.assertIn('声纹未匹配',self.ask(score=.58)['reason'])
        self.arm('周宁')
        k=self.ask(score=.93)['line']
        self.assertEqual(self.read(k)['phase'],'待播')
        with app.db() as c:c.execute("delete from voices")
        time.sleep(.4)
        self.assertEqual(self.read(k)['phase'],'已取消')
    def test_changed_question(self):
        self.arm()
        j=self.ask()
        with app.db() as c:c.execute("update lines set text='撤回这个问题' where id=?",(j['line'],))
        time.sleep(.35)
        self.assertEqual(self.read(j['line'])['phase'],'已取消')
    def test_task(self):
        origin=self.add('我负责周五提交星河测试报告。','past')
        other=self.add('我负责周一提交远航测试报告。','past')
        progress=self.add('星河测试报告进度已经达到百分之七十。')
        j=self.ask('星河测试报告目前进度多少？')
        self.assertEqual((j['ref'],j['other']),(progress,origin),j)
        self.assertIn('70%',j['answer'])
        check=self.ask('星河测试报告现在谁负责？')
        self.assertIn('周宁',check['answer'])
        with app.db() as c:c.execute("update items set owner='陈可',state='已确认' where line=?",(origin,))
        self.assertIsNone(self.read(check['line']))
        self.assertIn('陈可',self.ask('星河测试报告现在谁负责？')['answer'])
    def test_privacy(self):
        self.add('星河版本周五上线。','past')
        j=self.ask()
        self.assertEqual(j['mode'],'原话')
        res=app.app.test_client().post('/api/settings/save',json=dict(recall=False),base_url='http://127.0.0.1:'+str(app.PORT),headers={'X-Session':app.TOKEN})
        self.assertEqual(res.status_code,200,res.data)
        self.assertIsNone(self.read(j['line']))
        self.assertIsNone(self.ask()['ref'])
    def test_same_turn(self):
        self.add('星河版本确定周三发布。星河版本确定周五发布。')
        self.arm()
        self.assertEqual(self.ask()['mode'],'冲突')
        self.assertIsNone(self.bot.info())
    def test_ambiguous_voice(self):
        with patch('app.identify',return_value=(None,.88)),patch('app.profiles',return_value=[]):
            k=app.add_line('now','system',0,30000,'有人提问吗？',vector=object(),speaker='周宁')
        with app.db() as c:self.assertIsNone(c.execute('select score from lines where id=?',(k,)).fetchone()[0])
    def test_no_guess(self):
        self.add('远航测试报告已于周三发布。')
        self.assertIsNone(self.ask('星河测试报告哪天发布？')['ref'])
        self.add('星河版本预计周五发布。')
        self.arm()
        self.assertIn('核对',self.ask()['reason'])


class JoinPolicy(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        db=patch.multiple(app,DATA=Path(t.name),DB=Path(t.name)/'temporary.db')
        db.start();self.addCleanup(db.stop);app.init()
        self.url='echo-room:wemeet:123456789'
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('m','核对','准备中')")
            c.execute("insert into calendar(title,due,url,mid,state) values('核对','2027-01-01T12:00:00',?,'m','正在打开')",(self.url,))
    def invoke(self,fn):
        import callwatch,native_meeting
        with patch.object(native_meeting,'launch',return_value=True) as launch,patch.object(callwatch,'desktop',return_value={}),patch.object(callwatch,'ui_probe',side_effect=fn):
            native_meeting.start(app.db,1,self.url)
            self.assertTrue(native_meeting._lock.acquire(timeout=4))
            native_meeting._lock.release()
            return launch.call_count
    def test_cancel_while_checking(self):
        def check(*args):
            with app.db() as c:c.execute("update calendar set state='已取消'")
            return ''
        self.assertEqual(self.invoke(check),0)
    def test_uncertain(self):
        checks=[]
        def probe(handles,code=None,key=None):
            checks.append(code)
            return 'uncertain' if code else ''
        self.assertEqual(self.invoke(probe),1)
        self.assertEqual(checks,[None,'123456789'])
        with app.db() as c:self.assertIn('手动核对',c.execute('select state from calendar').fetchone()[0])
    def test_no_repeat(self):
        checks=[]
        def probe(handles,code=None,key=None):
            checks.append(code)
            return ['','filled','submitted','live'][len(checks)-1]
        self.assertEqual(self.invoke(probe),1)
        self.assertEqual(checks,[None,'123456789','123456789',None])
