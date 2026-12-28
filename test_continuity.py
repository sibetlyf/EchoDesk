"""Recording lifecycle, calendar deduplication and UIA polling with controlled events."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Event
from unittest.mock import Mock,patch
import tempfile,time,unittest
import app,assistant_tools,auto_join,callwatch

class Continuity(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        data=Path(folder.name)
        scoped=patch.multiple(app,DATA=data,DB=data/'test.sqlite')
        scoped.start();self.addCleanup(scoped.stop)
        app.init()
        self.client=app.app.test_client()
        self.url='echo-room:wemeet:123456789'
        self.join=dict(url='123456789',platform='wemeet',title='项目评审',automatic=True)
        self.active=None
        self.begin=Mock(return_value='automatic')
        self.control=Mock()
        self.w=callwatch.Supervisor(app.db,self.begin,self.control,lambda:self.active)
    def post(self,body,code=200):
        res=self.client.post('/api/join',base_url='http://127.0.0.1:'+str(app.PORT),headers={'X-Session':app.TOKEN},json=body)
        self.assertEqual(res.status_code,code,res.get_data(as_text=True)[:128])
        return res.get_json()
    def schedule(self,now):
        with app.db() as c:
            return c.execute('insert into calendar(title,due,url,auto) values(?,?,?,1)',('周例会',now.isoformat(timespec='seconds'),self.url)).lastrowid
    def test_early_entry_suppresses_scheduled_relaunch(self):
        now=datetime.now()
        event=self.schedule(now)
        with patch.object(auto_join,'start') as start:
            first=self.post(self.join)
            self.assertEqual(self.post(self.join)['id'],first['id'])
            assistant_tools.tick(app.db,self.fail,now,self.fail)
            self.assertEqual(self.post(dict(event=event))['id'],first['id'])
            start.assert_called_once()
        with app.db() as c:
            self.assertEqual(c.execute('select count(*) from meetings').fetchone()[0],1)
            self.assertEqual(c.execute('select mid from calendar where id=?',(event,)).fetchone()[0],first['id'])
    def test_waiting_clicks_and_explicit_retry(self):
        now=datetime.now()
        event=self.schedule(now)
        start=Mock()
        assistant_tools.tick(app.db,self.fail,now,start)
        with app.db() as c:
            c.execute("update calendar set state='已提交，等待主持人准入' where id=?",(event,))
        with patch.object(auto_join,'start') as launch:
            mid=self.post(dict(event=event))['id']
            self.assertTrue(self.post(dict(mid=mid,retry=True))['reused'])
            self.assertEqual(self.post(dict(watch='wemeet'))['id'],mid)
            launch.assert_not_called()
            with app.db() as c:
                c.execute("update calendar set state='未找到客户端，请先启动软件或使用邀请链接' where id=?",(event,))
            self.assertTrue(self.post(dict(mid=mid,retry=True))['automatic'])
            self.assertTrue(self.post(dict(mid=mid,retry=True))['reused'])
            launch.assert_called_once()
    def test_stale_or_cancelled_invitation(self):
        now=datetime.now()
        event=self.schedule(now)
        with app.db() as c:
            c.execute("update calendar set state='已取消' where id=?",(event,))
            old=assistant_tools.prepare(c,'昨天',self.url)
            c.execute("update meetings set created=datetime('now','localtime','-1 day') where id=?",(old,))
        with patch.object(auto_join,'start') as launch:
            self.post(dict(event=event),400)
            self.assertNotEqual(self.post(self.join)['id'],old)
            launch.assert_called_once()
    def test_two_prepared_rooms_must_be_disambiguated(self):
        with app.db() as c:
            ids=[assistant_tools.prepare(c,str(i),self.url,True) for i in range(2)]
        choice=self.post(dict(watch='wemeet'))
        self.assertEqual({r['id'] for r in choice['choices']},set(ids))
        self.assertNotIn('url',choice['choices'][0])
        self.post(dict(watch='wemeet',selected='stale'),400)
        self.assertEqual(self.post(dict(watch='wemeet',selected=ids[0]))['id'],ids[0])
    def test_same_number_after_stop_creates_one_fresh_record(self):
        with app.db() as c:
            old=assistant_tools.prepare(c,'旧会',self.url)
            c.execute("update meetings set status='复核中',note='原稿' where id=?",(old,))
        with patch.object(app.native,'launch',return_value=True) as launch:
            fresh=self.post(dict(mid=old))['id']
            self.assertNotEqual(fresh,old)
            self.assertEqual(self.post(dict(mid=old))['id'],fresh)
            self.assertEqual(self.post(self.join)['id'],fresh)
            launch.assert_called_once()
        with app.db() as c:
            self.assertEqual(tuple(c.execute('select status,note from meetings where id=?',(old,)).fetchone()),('复核中','原稿'))
            self.assertEqual([r['id'] for r in app.prepared_for(c,'wemeet')],[fresh])

    def test_exit_then_fast_reentry(self):
        self.active='first'
        self.w.follow('wemeet','first')
        def emit(signal):
            self.w.apply('wemeet','腾讯会议','auto',signal,time.monotonic(),90,{'mic':1})
        for signal in ('live','live','reconnect','absent','absent','live','live'):emit(signal)
        self.assertEqual([r.args[1] for r in self.control.call_args_list],['suspend','finish'])
        self.begin.assert_not_called()
        self.active=None
        emit('live');emit('live')
        self.begin.assert_called_once()
        self.assertEqual(self.w.bindings['wemeet'],'automatic')

    def test_window_exit_with_lobby_and_minimized(self):
        win=(41,'VideoMainWindow','腾讯会议')
        home=(42,'Main','腾讯会议')
        windows=[win,home]
        self.active='manual'
        self.w.follow('wemeet','manual')
        with patch.object(callwatch,'desktop',return_value={'wemeet':{'windows':windows}}),patch.object(callwatch,'ui_probe',return_value='') as probe:
            self.w.scan();self.w.scan()
            probe.return_value='lobby'
            with patch.object(callwatch.ct.windll.user32,'IsIconic',return_value=True):
                self.w.scan();self.w.scan()
                self.control.assert_not_called()
            windows.remove(win)
            self.w.scan();self.w.scan()
            self.assertEqual([r.args[1] for r in self.control.call_args_list],['suspend','finish'])

    def test_manual_first_then_client(self):
        self.active='manual'
        self.w.follow('wemeet',self.active)
        def emit(signal):
            self.w.apply('wemeet','腾讯会议','auto',signal,time.monotonic(),90,{'mic':1})
        for signal in ['running','waiting','live']:emit(signal)
        self.assertEqual(self.w.connection('manual')['phase'],'pending')
        emit('live')
        self.assertEqual(self.w.connection('manual')['phase'],'active')
        emit('reconnect')
        gap=self.w.connection('manual')
        self.assertTrue(89<=gap['remaining']<=90)
        for sig in ('live','live','ended','ended'):emit(sig)
        self.assertEqual([args.args[1] for args in self.control.call_args_list],['suspend','resume','suspend','finish'])
        self.assertIsNone(self.w.connection('manual'))
        self.begin.assert_not_called()
    def test_manual_stop_before_first_confirmation(self):
        self.active='manual'
        self.w.follow('wemeet',self.active)
        self.active=None
        for _ in range(3):self.w.apply('wemeet','腾讯会议','auto','live',time.monotonic(),90,{'mic':1})
        self.begin.assert_not_called()
        self.assertFalse(self.w.pending)
        self.assertFalse(self.w.bindings)
    def test_slow_client_does_not_block_second_signal(self):
        blocked=Event()
        def probe(handles):
            if handles==[1]:blocked.wait(4)
            return 'live'
        procs={'wemeet':dict(windows=[(1,'App','测试')]),'dingtalk':dict(windows=[(2,'App','测试')])}
        with patch.object(callwatch,'desktop',return_value=procs),patch.object(callwatch,'ui_probe',side_effect=probe),ThreadPoolExecutor(2) as pool:
            try:
                t=time.monotonic()
                self.w.scan(pool)
                self.w.scan(pool)
                self.assertLess(time.monotonic()-t,1.5)
                self.assertEqual(self.w.states['dingtalk']['phase'],'active')
                self.assertEqual(self.w.states['wemeet']['signal'],'running')
                self.assertEqual(self.w.states['wemeet']['phase'],'idle')
                self.assertNotIn('wemeet',self.w.bindings)
                future=self.w.inflight['wemeet'][1]
                self.w.set_rule(dict(key='wemeet',mode='off'))
                blocked.set();future.result(2)
                self.w.scan(pool)
                self.assertEqual(self.w.states['wemeet']['signal'],'running')
            finally:blocked.set()
    def test_new_waiting_room_after_confirmed_end(self):
        life=callwatch.Life()
        calls=[life.step(x,t) for t,x in enumerate(['live','live','ended','ended','waiting','waiting','live','live'])]
        self.assertEqual(calls,['','start','suspend','finish','','','','start'])
        declined=callwatch.Life('blocked')
        self.assertFalse(any(declined.step(x,t) for t,x in enumerate(['waiting','waiting','live','live'])))
    def test_timeout_only_rechecks_read_only(self):
        from subprocess import TimeoutExpired
        def pid(hwnd,ptr):ptr._obj.value=1123
        for observed,expected in [(b'live','live'),(b'waiting','waiting'),(b'preview','uncertain'),(None,'uncertain')]:
            timeout=TimeoutExpired('CallProbe',3.5)
            replies=[timeout,Mock(returncode=0,stdout=observed) if observed else timeout]
            with patch.object(callwatch.ct.windll.user32,'GetWindowThreadProcessId',side_effect=pid),patch.object(callwatch.subprocess,'run',side_effect=replies) as run:
                self.assertEqual(callwatch.ui_probe([123],'123456789'),expected)
                self.assertEqual([a.args[0][-1] for a in run.call_args_list],['123456789','-'])
    def test_preview_beats_window_class(self):
        self.assertEqual(callwatch.classify('wemeet',[(1,'VideoMainWindow','')],'preview'),'running')
    def test_web_automation_stops_if_meeting_closed(self):
        page=Mock()
        page.is_closed.return_value=False
        page.url='https://meet.google.com/abc-defg-hij'
        page.evaluate.return_value='sent'
        update=Mock()
        auto_join.attempt(page,page.url,update,active=Mock(side_effect=[True,False]))
        page.evaluate.assert_called_once()
        update.assert_called_once_with('已提交加入请求')

class BackgroundExit(unittest.TestCase):
    def test_process_resident(self):
        for signal,seconds in [('running',10),('lobby',3)]:
            life=callwatch.Life()
            for i,s in enumerate(['live','live',signal,signal]):life.step(s,i)
            self.assertEqual(life.step(signal,2+seconds-.1),'')
            self.assertEqual(life.step(signal,2+seconds),'finish')
            self.assertEqual(life.step(signal,5+seconds),'')
    def test_network_and_transient(self):
        life=callwatch.Life()
        for t,s in enumerate(['live','live','reconnect','running','running']):life.step(s,t)
        self.assertEqual(life.step('running',24),'')
        life.step('live',25)
        self.assertEqual(life.step('live',26),'resume')
        self.assertEqual(life.step('running',27),'suspend')
        life.step('live',28)
        self.assertEqual(life.step('live',29),'resume')
    def test_unique_binding(self):
        w=callwatch.Supervisor(None,None,None,lambda:'rec')
        w.config=lambda:({},90)
        w.lives={key:callwatch.Life(phase='active',last='live',count=3) for key in ('wemeet','dingtalk')}
        w.follow_unique('rec')
        self.assertFalse(w.bindings)
        w.lives.pop('dingtalk')
        w.follow_unique('rec')
        self.assertEqual(w.bindings,{'wemeet':'rec'})

    def test_custom_hidden(self):
        w=callwatch.Supervisor(None,None,None,lambda:None)
        w.config=lambda:({'custom':{'mode':'ask','name':'App'}},90)
        with patch.object(callwatch,'desktop',return_value={'custom':dict(windows=[])}):
            w.scan();w.scan()
        self.assertEqual(w.states['custom']['phase'],'idle')
