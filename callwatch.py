"""Windows call signals. A process is NOT proof of a call."""
import ctypes as ct
from ctypes import wintypes as w
import hashlib, os, time, json, re, subprocess, threading
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor,wait
import psutil
import native_meeting as native
from runtime_paths import ROOT

MORE = {
    'zoom':('Zoom','zoom.exe','cpthost.exe'),
    'teams':('Microsoft Teams','ms-teams.exe','teams.exe'),
    'webex':('Webex','webex.exe','atmgr.exe'),
    'voov':('VooV','voovmeeting.exe'),
}
APPS={**native.APPS,**MORE}
BY_EXE={name:k for k,(_, *names) in APPS.items() for name in names}
CLASSES={'wemeet':{'VideoMainWindow','MeetingMainWindow','FloatSpeakingWnd','MeetingView'},
 'cloudvideo':{'VideoCellWnd','ParticipantWnd','VideoMainWindow'},
 'feishu':{'VideoConference','MeetingWindow'},'dingtalk':{'MeetingWindow','DingTalkMeetingWindow'},
 'zoom':{'ZPContentViewWndClass','ZPFloatVideoWndClass'}}
TITLE=re.compile(r'正在开会|会议进行中|视频会议中|会议中\s*[-·|]|Zoom Meeting|Microsoft Teams meeting|Webex Meeting',re.I)
END=re.compile(r'会议已结束|已离开会议|主持人已结束|meeting has ended|you left the meeting',re.I)
RECONNECT=re.compile(r'重连中|重新连接|网络连接中断|reconnecting|trying to connect',re.I)
def path_id(path):
    return 'exe-'+hashlib.sha256(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()[:32]

def process_key(name,path):
    # Reading the executable path of an elevated client may be denied even if its name is visible.
    name=os.path.basename(name or path or '').casefold()
    if name and not name.endswith('.exe'):name+='.exe'
    return name, BY_EXE.get(name)


def desktop(all_apps=False):
    user=ct.windll.user32
    processes={}
    for p in psutil.process_iter(['name','exe']):
        path=p.info.get('exe') or ''
        n,builtin=process_key(p.info.get('name'),path)
        if not n or p.pid==os.getpid():continue
        if all_apps:
            if not path and not builtin:continue
            key=path_id(path) if path else builtin
        else:
            if not builtin:continue
            key=builtin
        processes[p.pid]=(key,n,path)
    groups={}
    for key,n,path in processes.values():
        groups.setdefault(key,dict(key=key,name=n if all_apps else APPS[key][0],exe=n,path=path,windows=[]))
    @ct.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(h,_):
        hwnd=w.HWND(h)
        if not user.IsWindowVisible(hwnd):return True
        pid=w.DWORD()
        user.GetWindowThreadProcessId(hwnd,ct.byref(pid))
        if pid.value not in processes:return True
        key=processes[pid.value][0]
        cl=ct.create_unicode_buffer(144)
        title=ct.create_unicode_buffer(400)
        user.GetClassNameW(hwnd,cl,len(cl))
        user.GetWindowTextW(hwnd,title,len(title))
        if title.value or cl.value in CLASSES.get(key,()):
            groups[key]['windows'].append((int(h),cl.value,title.value))
        return True
    user.EnumWindows(visit,0)
    return groups

def ui_probe(handles,code='',expected=''):
    if not handles:return ''
    try:
        targets=[]
        for hwnd in handles[:10]:
            pid=w.DWORD()
            ct.windll.user32.GetWindowThreadProcessId(w.HWND(hwnd),ct.byref(pid))
            if not pid.value:continue
            if expected:
                try:
                    if psutil.Process(pid.value).name().lower() not in APPS[expected][1:]:continue
                except psutil.Error:continue
            targets.append(f"{hwnd}:{pid.value}")
        if not targets:return ''
        r=subprocess.run([str(ROOT/'CallProbe.exe'),','.join(targets),code or '-'],
            timeout=3.5,creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True)
        if code and r.returncode:return 'uncertain'
        return r.stdout.decode('ascii','ignore').strip()
    except subprocess.TimeoutExpired:
        # The action may already have reached the client. Recheck without a code;
        # a read-only timeout terminates immediately and can never submit again.
        if not code:return ''
        observed=ui_probe(handles,'',expected)
        return observed if observed in ('live','waiting','reconnect','ended') else 'uncertain'
    except OSError:return ''

def classify(key,windows,hint=''):
    if hint=='reconnect' or any(RECONNECT.search(t) for _,_,t in windows):return 'reconnect'
    if hint=='waiting':return 'waiting'
    if hint=='preview':return 'running'
    if hint=='lobby':return 'lobby'
    if hint=='ended' or any(END.search(t) for _,_,t in windows):return 'ended'
    if hint=='live' or any(cl in CLASSES.get(key,()) for _,cl,_ in windows):return 'live'
    if any(TITLE.search(t) for _,_,t in windows):return 'possible'
    return 'running' if windows else 'absent'

@dataclass
class Life:
    phase:str='idle'
    since:float=0
    count:int=0
    last:str=''
    grace:int=90
    ended_cleanly:bool=False
    notice:str=''
    label:str=''
    stable_since:float=0
    reconnecting:bool=False

    def deadline(self):
        if self.last in ('absent','closed'):return self.stable_since+.5
        end=self.since+self.grace
        if self.reconnecting:return end
        if self.last=='lobby':return min(end,self.stable_since+3)
        if self.last=='running':return min(end,self.stable_since+10)
        return end

    def step(self,signal,now):
        if signal!=self.last:self.stable_since=now
        self.count=self.count+1 if signal==self.last else 1
        self.last=signal
        if self.phase=='blocked':
            if (signal in ('absent','closed','running','ended','lobby') and self.count>=3) or (self.ended_cleanly and signal=='waiting' and self.count>=2):
                self.phase='idle'
                self.ended_cleanly=False
            return ''
        if self.phase=='idle' and signal=='live' and self.count>=2:
            self.phase='active';return 'start'
        if self.phase=='active' and signal!='live':
            self.reconnecting=signal in ('reconnect','waiting')
            self.since=now;self.phase='gap';return 'suspend'
        if self.phase=='gap':
            # A confirmed exit overrides a previous reconnect indication.
            if signal in ('absent','closed') and self.count>=2:
                self.phase='idle';self.reconnecting=False;self.notice=''
                return 'finish'
            if signal in ('reconnect','waiting'):self.reconnecting=True
            returned=signal in ('running','lobby') and not self.reconnecting and self.count>=3 and now>=self.deadline()
            if (signal=='ended' and self.count>=2) or returned or now-self.since>=self.grace:
                self.ended_cleanly=returned or signal=='ended' and self.count>=2
                self.phase='blocked';return 'finish'
            if signal=='live' and self.count>=2:
                self.phase='active';return 'resume'
        return ''

SCHEMA="""
create table if not exists minimal_profile(id integer primary key check(id=1),record integer not null);
create table if not exists triggers(key text primary key,name text, mode text, options text);
create table if not exists observations(id integer primary key, mid text, kind text, detail text, at text default(datetime('now','localtime')));
create table if not exists watch_settings(key text primary key, value text);
"""
def setup(c):
    c.executescript(SCHEMA)
    c.execute("create trigger if not exists clear_log after delete on meetings begin delete from observations where mid=old.id; end;")
    c.execute("insert or ignore into watch_settings values ('grace','90')")

class Supervisor:
    def __init__(self,db,begin,control,current):
        self.db,self.begin,self.control,self.current=db,begin,control,current
        self.lives={};self.bindings={};self.states={};self.lock=threading.RLock()
        self.pending={}
        self.call_handles={}
        self.finishing={}
        self.inflight={}
        self.stop=threading.Event()
        self.rescan=threading.Event()
        self.generation=0
        self.notify=lambda m:None
        self.problem=''
    def log(self,mid,kind,detail):
        with self.db() as c:
            c.execute('insert into observations(mid,kind,detail) values(?,?,?)',(mid,kind,detail))
            c.execute('delete from observations where id < (select max(id)-1500 from observations)')
    def config(self):
        with self.db() as c:
            rules={r['key']:dict(r) for r in c.execute("select * from triggers")}
            if c.execute('select 1 from minimal_profile where record=1').fetchone():
                tracks=json.dumps({'mic':{'default':True},'system':{'default':True}})
                for key,(name,*_) in APPS.items():
                    # Explicit user choices always win, including ask and off.
                    rules.setdefault(key,dict(key=key,name=name,mode='auto',options=tracks))
            return rules,int(c.execute("select value from watch_settings where key='grace'").fetchone()[0])
    def set_rule(self,d):
        key=d.get('key',''); mode=d.get('mode','ask')
        if mode not in ('ask','auto','off','remove'):raise ValueError('请选择触发方式')
        with self.lock:
            rules,_=self.config()
            if key in APPS:name=APPS[key][0]
            elif key in rules:name=rules[key]['name']
            else:
                found=desktop(True).get(key)
                if not found:raise ValueError('应用已退出，请刷新列表')
                name=found['name']
            if mode=='auto':
                if d.get('consent') is not True:raise ValueError('请先确认已获录音许可')
                if not d.get('tracks'):raise ValueError('请至少选择一路音频')
            with self.db() as c:
                if mode=='remove':c.execute("delete from triggers where key=?",(key,))
                else:c.execute("insert or replace into triggers values(?,?,?,?)",(key,name,mode,json.dumps(d.get('tracks',{}))))
            self.pending.pop(key,None)
            if key in self.bindings:
                self.control(self.bindings.pop(key),'finish')
                self.lives[key]=Life('blocked')
            else:self.lives.pop(key,None)
            self.generation+=1
            self.rescan.set()
    def follow_unique(self,mid):
        with self.lock:
            keys=[k for k,v in self.lives.items() if k in APPS and v.phase=='active' and v.last=='live' and v.count>=2 and k not in self.bindings]
            if len(keys)==1:self.follow(keys[0],mid)

    def follow(self,key,mid):
        """A recording started by the user may precede the client's live controls."""
        with self.lock:
            if not key or self.current()!=mid:return
            rule=self.config()[0].get(key,{})
            if (key not in APPS and not rule) or rule.get('mode')=='off':return
            life=self.lives.get(key)
            if life and life.phase=='active' and life.last=='live' and life.count>=2:
                self.bindings[key]=mid
                self.pending.pop(key,None)
            else:
                self.pending[key]=mid
                self.lives[key]=Life()
            self.rescan.set()
    def connection(self,mid):
        if not mid or self.current()!=mid:return None
        with self.lock:
            for key,m in self.pending.items():
                if mid==m:return dict(phase='pending',key=key)
            for key,m in self.bindings.items():
                if mid!=m:continue
                life=self.lives[key]
                left=max(0,int(life.deadline()-time.monotonic()+.999)) if life.phase=='gap' else None
                return dict(phase=life.phase,key=key,remaining=left,closing=life.phase=='gap' and (life.last in ('closed','absent') or not life.reconnecting and life.last in ('running','lobby')))
    def alerts(self):
        with self.lock:
            return [dict(id=v.notice,key=k,name=v.label,mid=self.bindings.get(k,''))
                    for k,v in self.lives.items() if v.notice and v.phase=='active' and v.last=='live']

    def apply(self,key,name,mode,signal,now,grace,options):
        with self.lock:
            life=self.lives.setdefault(key,Life())
            life.grace=grace
            mid=self.bindings.get(key)
            pending=self.pending.get(key)
            if pending and (self.current()!=pending or mode=='off'):
                self.pending.pop(key,None);pending=None
                life.phase='blocked'
            if mid and self.current()!=mid:
                self.bindings.pop(key,None);mid=None;life.phase='blocked'
            if mode=='off':life.phase='blocked';return
            # Don't consume a new live edge while the previous WAV is draining.
            if key in self.finishing:
                if self.finishing[key]==self.current() and signal=='live':return
                if self.finishing[key]!=self.current():self.finishing.pop(key)
            action=life.step(signal,now)
            if not action:return
            if action=='start':
                life.notice='' if pending else str(time.monotonic_ns())
                life.label=name
                if pending:
                    self.bindings[key]=self.pending.pop(key)
                    self.log(pending,'bound',name+' · 手动记录已关联通话')
                elif mode=='auto' and not self.current():
                    try:
                        mid=self.begin(key,name,options)
                        self.bindings[key]=mid
                        self.log(mid,'start',name+' · 触发已授权的自动记录')
                    except Exception as exc:
                        self.log(None,'error',name+' · '+str(exc)[:140])
                        self.notify('未能自动记录，请检查设备')
                else:
                    self.log(None,'detected',name+' · 请确认是否记录')
                    self.notify('发现活动 · '+name)
            elif mid:
                self.control(mid,action)
                self.log(mid,action,{'suspend':'失去通话信号，暂停采集','resume':'通话恢复，继续同一份转写','finish':'已确认结束或重连超时，开始整理'}[action])
                if action=='finish':
                    self.finishing[key]=mid
                    self.bindings.pop(key,None)
    def probe_batch(self,procs,rules,generation,pool):
        # Do not serialize UI Automation timeouts across all open clients. A slow
        # app owns at most one future; discard results for retired HWNDs/rules.
        active={}
        for key,p in procs.items():
            if key not in APPS or rules.get(key,{}).get('mode')=='off':continue
            handles=[h for h,_,_ in p['windows']]
            if not handles:continue
            active[key]=(generation,tuple(handles))
        if pool is None:return {k:ui_probe(list(v[1])) for k,v in active.items()}
        for k,(stamp,future) in list(self.inflight.items()):
            if active.get(k)!=stamp:
                if future.done() or future.cancel():self.inflight.pop(k)
                else:self.inflight[k]=(None,future)
        fresh=[]
        for k,stamp in active.items():
            if k not in self.inflight:
                job=pool.submit(ui_probe,list(stamp[1]))
                self.inflight[k]=(stamp,job)
                fresh.append(job)
        if fresh:wait(fresh,timeout=.32)
        hints={}
        for k,stamp in active.items():
            prior,job=self.inflight[k]
            if prior==stamp and job.done():
                self.inflight.pop(k)
                hints[k]=job.result()
            else:hints[k]=None
        return hints
    def scan(self,pool=None):
        with self.lock:
            rules,grace=self.config()
            generation=self.generation
        procs=desktop()
        custom=desktop(True) if any(x not in APPS for x in rules) else {}
        hints=self.probe_batch(procs,rules,generation,pool)
        states={}
        for k in dict.fromkeys([*APPS,*rules]):
            r=rules.get(k,{});mode=r.get('mode','ask')
            name=r.get('name') or APPS[k][0]
            p=(procs if k in APPS else custom).get(k)
            windows=p['windows'] if p else []
            previous=self.call_handles.get(k,set())
            gone=not windows or bool(previous and previous.isdisjoint(h for h,_,_ in windows))
            if k not in APPS:sig='live' if windows else 'running' if p else 'absent'
            elif not p:sig='absent'
            else:
                if k in hints and hints[k] is None:
                    if k in self.states and self.states[k]['signal']!='absent':
                        states[k]=self.states[k]
                    else:
                        states[k]=dict(key=k,name=name,signal='running',mode=mode,phase='idle',mid='',custom=False)
                    continue
                sig=classify(k,windows,hints.get(k,''))
                if sig=='absent':sig='running'
                if sig=='live':
                    self.call_handles[k]={h for h,cl,_ in windows if cl in CLASSES.get(k,()) or len(windows)==1}
                elif sig in ('running','lobby') and self.states.get(k,{}).get('signal')=='live':
                    if any(h in self.call_handles.get(k,()) and ct.windll.user32.IsIconic(w.HWND(h)) for h,_,_ in windows):
                        sig='live'
                elif sig not in ('running','lobby','possible','reconnect','waiting'):self.call_handles.pop(k,None)
            with self.lock:
                # A rule edit can race a slow window probe. Never apply a stale grant.
                if generation!=self.generation:return
                if mode=='auto' or k in self.bindings:
                    fresh,grace=self.config()
                    if fresh.get(k,{})!=r:continue
                observed='closed' if gone and sig in ('running','lobby','possible') else sig
                self.apply(k,name,mode,observed,time.monotonic(),grace,json.loads(r.get('options','{}')))
                if self.lives[k].phase=='idle':self.call_handles.pop(k,None)
                life=self.lives[k]
                states[k]=dict(key=k,name=name,signal=sig,mode=mode,phase=life.phase,mid=self.bindings.get(k,''),custom=k not in APPS)
        with self.lock:
            if self.generation==generation:self.states=states
    def loop(self):
        with ThreadPoolExecutor(max_workers=4,thread_name_prefix='call-probe') as pool:
            while not self.stop.is_set():
                self.rescan.clear()
                try:self.scan(pool);self.problem=''
                except Exception as e:self.problem=str(e)[:130]
                settling=any(l.count==1 and l.last in ('live','ended') for l in self.lives.copy().values())
                self.rescan.wait(.18 if settling or self.inflight else .5 if self.bindings else .65 if any(p.get('signal') in ('possible','waiting','running') for p in self.states.copy().values()) else .85)


