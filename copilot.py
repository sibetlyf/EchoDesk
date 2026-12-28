"""Event driven, local live assistant. A fresh, one-shot grant is required for speech."""
import re,time,threading,queue,io,secrets
import soundfile as sf
import engine,briefcase,speech,reply_context,personal_voice as voice

risk=re.compile(r'金额|款|元|钱|价格|预算|费用|折扣|合同|授权|批准|同意|担保|承诺|保证|签|账户|客户|密码|地址|电话|薪|保密|机密|内部|离职|人事|转账|付款|隐私|删除|撤销|邮件|发送|不要|不对|不能|改成|更正|取消|推迟|变更|[0-9]{6}|https?|¥|[$￥%]',re.I)
ask=reply_context.ASK
def norm(x):return re.sub(r'[\W_]+','',x.lower())

def schema(c):
    voice.schema(c)
    c.executescript("""
    create table if not exists live_jobs(line integer primary key references lines on delete cascade,
      phase text,answer text default '',source text default '',reason text default '',created text default(datetime('now','localtime')));
    create table if not exists grounding(
      line integer primary key references live_jobs(line) on delete cascade,
      note integer references notes(id) on delete cascade,
      ref integer references lines(id) on delete cascade,
      check ((note is null)!=(ref is null)));
    create index if not exists grounding_note on grounding(note);
    create index if not exists grounding_ref on grounding(ref);
    create trigger if not exists outdated_quote before update of text,speaker on lines
      when old.text<>new.text or old.speaker<>new.speaker begin
        delete from live_jobs where phase='草稿' and (line=old.id or line in (select line from grounding where ref=old.id));
    end;
    create trigger if not exists deleted_quote before delete on lines begin
        delete from live_jobs where phase='草稿' and line in (select line from grounding where ref=old.id);
    end;
    update live_jobs set phase='已过期',reason='助手重新启动，未继续发言' where phase in ('分析','待播','播报中');
    """)

def grounded(c,line):
    cfg=engine.settings(c)
    result=reply_context.lookup(c,line,cfg)
    if result['mode']!='原话':return result
    answer=result['answer']
    # Only learn a short discourse marker from local microphone speech with explicit opt-in.
    if cfg.get('styleLocal'):
        markers=[re.match(r'^(我这边看|我补充一下|简单说|好的|嗯|我理解的是|我先同步一下)[，, ]',x[0]) for x in c.execute(
            "select text from lines where track='mic' order by id desc limit 160")]
        words=[m[1] for m in markers if m]
        if words:
            chosen=max(words,key=words.count)
            if words.count(chosen)>=2:answer=chosen+'，'+answer
    result['answer']=answer
    return result

def suggest_only(c,row):
    """An inferred question may create a grounded draft but has no access to speech grants."""
    key = row['id']
    if c.execute("select 1 from live_jobs where line=?",(key,)).fetchone():
        return
    start = time.perf_counter()
    result = grounded(c,row)
    c.execute("insert into live_jobs(line,phase,answer,source,reason) values(?,'草稿',?,?,'模型识别提问 · 仅供核对')",
              (key,result['answer'],result['source']))
    if result['note'] or result['ref']:
        c.execute("insert into grounding(line,note,ref) values(?,?,?)",(key,result['note'],result['ref']))
    c.execute("insert into answer_context(line,mode,ms,task,card,other) values(?,?,?,?,?,?)",
              (key,result['mode'],round((time.perf_counter()-start)*1000),result['task'],result['card'],result['other']))


def plan(c,line):
    result=grounded(c,line)
    return tuple(result[k] for k in ('answer','source','ref','note'))

def profile(c,name):
    if not name:return ()
    return tuple((x[0],x[1]) for x in c.execute("select id,vector from voices where name=? and space='camplus-zh-16k-v1' order by id",(name,)))

def can_speak(c,g,row,result,cfg):
    if not g:return ''
    if g['asker']:
        if (row['speaker']!=g['asker'] or row['score'] is None or row['score']<max(.6,cfg['threshold'])
            or row['stop']-row['start']<24000 or profile(c,g['asker'])!=g['identity']):
            return '提问人声纹未匹配，保留草稿'
    if result['mode']=='冲突' or (result['mode']=='待核对' and (result['ref'] or result['note'])):
        return '依据有变化，请本人核对'
    expected=reply_context.dates(g['answer'])
    actual=reply_context.dates(result['answer'])
    if expected and actual and expected!=actual:return '批准回复与已有时间或进度不符'
    return ''


def validate_text(alias,q,a):
    if not re.fullmatch(r'[\u4e00-\u9fffA-Za-z]{2,12}',alias) or not 5<=len(norm(q))<=40 or not ask.search(q):
        raise ValueError('请填写称呼和完整的问题，不含称呼，例如「新版本什么时候发布」')
    if not 3<=len(norm(a))<=36 or risk.search(alias+q+a) or ask.search(a) or re.search(r'[\r\n<>]',a):
        raise ValueError('仅允许简短事实答复，涉及敏感内容或承诺请本人处理')

import cloud_audio

def verify(text,wav,cfg=None):
    x,sr=sf.read(io.BytesIO(wav),dtype='float32')
    samples=voice.resample_poly(x,16000,sr)
    actual=cloud_audio.transcribe(samples,dict(cfg,dictionary='',language='zh')) if cfg else speech.transcribe(samples,'zh','')
    if norm(actual)!=norm(text):raise ValueError('回听识别与批准文本不一致，已阻止代答。请试听或调整措辞后重试')

class Assistant:
    def __init__(self,db,capture):
        self.db=db;self.capture=capture
        self.lock=threading.RLock()
        self.grant=None;self.serial=0;self.last=0;self.q=queue.Queue()
        self.worker=None;self.preview=None
    def cancel(self,mid=None):
        with self.lock:
            if mid is None or not self.grant or self.grant['mid']==mid:
                self.serial+=1;self.grant=None
    def active(self,mid):
        cap=self.capture()
        return bool(cap and cap.mid==mid and 'system' in cap.selected and not cap.paused.is_set()
            and not cap.stop.is_set() and not cap.recovering and not cap.network_hold)
    def check_audio(self,message,wav):
        if speech.model_store.ready('sensevoice'):return verify(message,wav)
        with self.db() as c:
            cfg=engine.settings(c)
            if not (cfg['cloudAudio'] and cfg['cloudTTS']):raise ValueError('请启用回听校验')
            cloud_audio.private(c,cfg)
        verify(message,wav,cfg)
    def sample(self,answer):
        message='这是智能助手，'+answer.strip()
        epoch=self.serial
        token=''
        with self.db() as c:
            cfg=engine.settings(c)
            if cfg['cloudTTS']:cloud_audio.tts_private(c,cfg)
        available=speech.model_store.ready('sensevoice') or (cfg['cloudTTS'] and cfg['cloudAudio'])
        # Synthesis can vary, even for identical prompts. Generate before the meeting turn.
        for punctuation in (('，',) if cfg['cloudTTS'] else ('，','。','， ')):
            if epoch!=self.serial:raise ValueError('已撤销，请重新试听')
            if cfg["cloudTTS"]:
                try:wav=cloud_audio.synth(message,cfg)
                except ValueError:
                    # A different voice needs explicit audition. Never arm it implicitly.
                    return '',cloud_audio.windows_voice(message)
            else:wav=voice.synth(self.db,'这是智能助手'+punctuation+answer.strip())
            if not available:break
            try:self.check_audio(message,wav)
            except ValueError:continue
            token=secrets.token_hex(16)
            break
        with self.lock:
            if epoch!=self.serial:raise ValueError('设置发生变化，请重新试听')
            self.preview=(token,message,wav,time.monotonic()+300) if token else None
        return token,wav
    def reset(self):
        with self.lock:
            self.preview=None;self.cancel()
    def arm(self,data):
        mid=data['mid'];alias=data['alias'].strip();q=data['question'].strip();a=data['answer'].strip()
        self.cancel()
        epoch=self.serial
        validate_text(alias,q,a)
        if data.get('consent') is not True or not self.active(mid):raise ValueError('需要本场授权和进行中的系统音轨')
        if data['route'] not in [r['id'] for r in voice.routes()]:raise ValueError('请选择独立的虚拟音频线路')
        with self.db() as c:
            if not engine.settings(c)['agent']:raise ValueError('请先启用会议 Agent')
            if c.execute('select 1 from agent_pauses where mid=?',(mid,)).fetchone():raise ValueError('请先恢复本场助手')
            asker=data.get('asker','').strip()
            identity=profile(c,asker)
            if asker and not identity:raise ValueError('所选提问人的本地声纹已不可用')
            base=c.execute("select ifnull(max(id),0) from lines where m=?",(mid,)).fetchone()[0]
        msg='这是智能助手，'+a
        with self.lock:
            saved=self.preview;self.preview=None
        if not saved or not saved[0] or saved[0]!=data.get('preview') or saved[1]!=msg or time.monotonic()>saved[3]:
            raise ValueError('请先生成并试听同一条回复，5 分钟内确认')
        wav=saved[2]
        self.check_audio(msg,wav)
        with self.lock:
            if epoch!=self.serial or not self.active(mid):raise ValueError('本次授权失效，请重新核对')
            self.grant=dict(mid=mid,asker=asker,identity=identity,question=q,cue=norm(alias+q),answer=msg,route=data['route'],wav=wav,base=base,
                expires=time.monotonic()+600,epoch=epoch,pending=False)
    def info(self):
        with self.lock:
            if self.grant and (self.grant['expires']<=time.monotonic() or not self.active(self.grant['mid'])):self.cancel()
            return {k:self.grant[k] for k in ('mid','cue','answer','pending','asker')} if self.grant else None
    def submit(self,mid,key,lag=0):
        if not key:return
        with self.lock:
            if not self.worker or not self.worker.is_alive():
                self.worker=threading.Thread(target=self.loop,daemon=True);self.worker.start()
            self.q.put((mid,key,time.monotonic()-lag,self.serial))
    def loop(self):
        while True:
            job=self.q.get()
            try:self.run(*job)
            except Exception:
                with self.db() as c:c.execute("update live_jobs set phase='已拦截',reason='执行失败，请人工核对' where line=?",(job[1],))
            finally:self.q.task_done()
    def run(self,mid,key,started,epoch):
        elapsed=time.perf_counter()
        with self.db() as c:
            c.execute("begin immediate")
            row=c.execute('select * from lines where id=? and m=?',(key,mid)).fetchone()
            cfg=engine.settings(c)
            if not row or row['track'] not in ('system','text') or not cfg['agent']:return
            if c.execute("select 1 from agent_pauses where mid=?",(mid,)).fetchone():return
            query=row['text']
            if risk.search(query):self.cancel(mid)
            grant=self.grant
            if not ask.search(query) and not (grant and grant['cue']==norm(query)):
                for item in c.execute("select kind,owner,due from items where line=?",(key,)):
                    if item['kind']=='待办' and not (item['owner'] and item['due']):
                        briefcase.event(c,mid,'待办核对','请补充负责人或期限 · '+query[:70])
                return
            if '这是智能助手' in norm(query):return
            if not c.execute("insert or ignore into live_jobs(line,phase) values(?,'分析')",(key,)).rowcount:return
            armed=self.grant
            invoked=armed and armed['mid']==mid and norm(query)==armed['cue']
            result=grounded(c,dict(row,text=armed['question']) if invoked else row)
            answer,source,ref,note=(result[k] for k in ('answer','source','ref','note'))
            briefcase.event(c,mid,'检索依据','已共享的知识库笔记' if note else source)
            g=armed
            auto=(row['track']=='system' and g and epoch==g['epoch'] and g['mid']==mid and not g['pending'] and key>g['base'] and
                not risk.search(query) and norm(query)==g['cue'] and started>self.last+30 and
                time.monotonic()-started<4 and self.active(mid) and g['expires']>time.monotonic())
            block=can_speak(c,g,row,result,cfg) if auto else ''
            if block:
                auto=False
                with self.lock:
                    if self.grant is g:self.cancel()
            if auto:
                g['evidence']=result
                answer=g['answer'];source='本人逐字批准 · 本场一次'
            elif ref or note:
                c.execute('insert into grounding(line,note,ref) values(?,?,?)',(key,note,ref))
            reason='3 秒内可取消' if auto else block or ('敏感问题 · 本人确认' if risk.search(query) else '仅建议 · 请核对依据')
            if not auto:
                c.execute('insert into answer_context(line,mode,ms,task,card,other) values(?,?,?,?,?,?)',
                          (key,result['mode'],round((time.perf_counter()-elapsed)*1000),result['task'],result['card'],result['other']))
            c.execute('update live_jobs set phase=?,answer=?,source=?,reason=? where line=?',('待播' if auto else '草稿',answer,source,reason,key))
        if auto:
            with self.lock:
                g['pending']=True
                g['turn']=tuple(row[k] for k in ('text','speaker','score','start','stop','track'))
            threading.Thread(target=self.deliver,args=(g,key,started),daemon=True).start()
    def deliver(self,g,key,start):
        mid=g['mid']
        def valid():
            if self.grant is not g or not self.active(mid) or time.monotonic()>min(g['expires'],start+28):return False
            cap=self.capture()
            if not cap or cap.partial or getattr(cap,'decoding',False) or getattr(cap,'pending',None) or not cap.work.empty() or max(cap.levels.copy().values(),default=0)>12:return False
            with self.db() as c:
                turn=c.execute('select text,speaker,score,start,stop,track from lines where id=? and m=?',(key,mid)).fetchone()
                if not turn or tuple(turn)!=g['turn'] or profile(c,g['asker'])!=g['identity']:return False
                return (engine.settings(c)['agent'] and not c.execute('select 1 from agent_pauses where mid=?',(mid,)).fetchone()
                    and c.execute("select max(id) from lines where m=?",(mid,)).fetchone()[0]==key
                    and bool(c.execute('select 1 from personal').fetchone()))
        phase='已取消';reason='检测到插话、断线、超时或授权变化'
        try:
            for _ in range(30):
                time.sleep(.1)
                if not valid():return
            if not valid():return
            with self.db() as c:
                c.execute('begin immediate')
                row=c.execute('select * from lines where id=? and m=?',(key,mid)).fetchone()
                if not row or grounded(c,dict(row,text=g['question']))!=g['evidence']:
                    reason='等待期间依据有变，已停止'
                    return
                c.execute("update live_jobs set phase='播报中',reason='虚拟线路' where line=?",(key,))
            if not valid():return
            import dsh_bridge
            def speak():
                if not valid():raise ValueError('代答授权失效')
                voice.output(g['wav'],g['route'],valid)
            dsh_bridge.authorized('voice_reply',speak)
            self.last=time.monotonic()
            phase='已输出';reason='已写入指定线路，接收端需独立确认'
        except Exception:reason='音频中断，未自动重试'
        finally:
            with self.lock:
                if self.grant is g:self.cancel()
            with self.db() as c:
                c.execute("update live_jobs set phase=?,reason=? where line=?",(phase,reason,key))
                if c.execute("select 1 from meetings where id=?",(mid,)).fetchone():briefcase.event(c,mid,phase,reason)
