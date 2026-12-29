"""Local second pass. Align diarized regions, verify identities and atomically reconcile evidence."""
import json,hashlib,threading,re,time,math
from collections import defaultdict,Counter
from difflib import SequenceMatcher
from pathlib import Path
import numpy as np
import soundfile as sf
import speech,engine,briefcase,cloud_audio,file_speech
from speech import RATE

import isolated_tracks
tracks=isolated_tracks.TRACKS
mutex=threading.Lock()

def setup(c):
    c.executescript("""
    create table if not exists participant_tracks(
       mid text references meetings(id) on delete cascade,track text,name text,
       primary key(mid,track));
    create table if not exists reading_copy(mid text primary key references meetings on delete cascade, stamp text, body text);
    create table if not exists rereads(mid text primary key references meetings on delete cascade,
       original text,basis text,proposal text default '[]',phase text,detail text default '',source text,progress int default 0);
    create table if not exists human_items(id integer primary key references items on delete cascade);
    create table if not exists fixed_names(line integer primary key references lines on delete cascade);
    update meetings set status='已整理' where status='复核中';
    update rereads set phase='中断',detail='上次未完成，保留原稿，可重新复核' where phase='处理中';
    """)
def parse_ali(result,total):
    if not isinstance(result,dict) or len(result.get('transcripts',[]))!=1:raise ValueError('请使用单声道结果文件，双轨请分别导入')
    rows=[]
    for v in result['transcripts'][0].get('sentences',[]):
        a=int(v['begin_time'])*16;b=int(v['end_time'])*16
        key=v.get('speaker_id')
        if key is not None and not re.fullmatch('[0-9]{1,6}',str(key)):raise ValueError('无效的说话人编号')
        if a<0 or b<=a or b>total+RATE//2 or a>=total:raise ValueError('时间戳超出音轨，请确认是同一份录音')
        text=v['text'].strip()
        if text:rows.append((a,min(b,total),str(key) if key is not None else '',text))
    if not rows:raise ValueError('结果缺少逐句时间戳')
    return sorted(rows)

def normalize(x):
    n=np.linalg.norm(x)
    return x/n if n>1e-7 else None

class People:
    """Independent mic and remote identities, cloud labels scoped to one audio track."""
    def __init__(self,known,threshold):
        self.known=known;self.threshold=threshold
        self.centers=[];self.label={};self.votes=defaultdict(list)
    def append(self,r,v,cluster):
        track=r['track']
        match=None
        if cluster:
            match=self.label.get((track,cluster))
        if match is None and v is not None and (not cluster or cluster.startswith('local-')):
            candidates=[(float(x@v),i) for i,(kind,x) in enumerate(self.centers) if kind==track and x is not None]
            best=sorted(candidates,reverse=True)
            if best and best[0][0]>=.50 and (len(best)==1 or best[0][0]-best[1][0]>.07):
                winner=best[0][1]
                if not cluster or not any(t==track and label.startswith(cluster.rsplit('-',1)[0]+'-') and other==winner for (t,label),other in self.label.items()):
                    match=winner
        if match is None and (cluster or v is not None):
            match=len(self.centers);self.centers.append((track,v))
        if cluster:self.label[track,cluster]=match
        if match is not None and v is not None:
            prev=self.centers[match][1]
            if prev is None or float(prev@v)>.52:self.centers[match]=(track,v if prev is None else normalize(prev*.85+v*.15))
            self.votes[match].append(v)
        r['group']=match
        r['speaker']='发言人 '+str(match+1) if match is not None else '未识别'
        r['score']=None
        r['evidence']='重叠或样本不足' if v is None else '未登记或相似度不足'
        if cluster and not cluster.startswith('local-'):
            r['cluster']=cluster
            if v is not None:
                winner,score=speech.identify(v,self.known,self.threshold)
                r['_direct']=winner
                r['_similarity']=score
        elif v is not None and self.known:
            r['_localMatch']=speech.identify(v,self.known,self.threshold)[0]
        return r
    def resolve(self,rows):
        verdict={}
        for key,vectors in self.votes.items():
            # Never average across conflicting confidently identified people.
            outcomes=[speech.identify(v,self.known,self.threshold) for v in vectors]
            names=Counter(n for n,_ in outcomes if n)
            scores=[score for _,score in outcomes if score is not None]
            chosen=None
            if len(names)==1:
                name,n=next(iter(names.items()))
                if n>=2 and n/len(vectors)>=.66 or len(vectors)==1 and min(scores)>=max(self.threshold+.09,.65):chosen=name
            verdict[key]=(chosen,max(scores,default=None),'同一编号存在不同声纹' if len(names)>1 else '')
        for row in rows:
            name,score,conflict=verdict.get(row['group'],(None,None,''))
            if 'cluster' in row:
                score=row.pop('_similarity',None)
                direct=row.pop('_direct',None)
                if not direct or name!=direct:name=None
            direct=row.pop('_localMatch',None)
            if direct and name and direct!=name:
                name=None
                conflict='单段声纹与整组不一致'
            row['score']=score
            if conflict:row['evidence']=conflict
            if name and not row.get('overlap') and (row['evidence']!='重叠或样本不足' or len(self.votes[row['group']])>=2):
                row.update(speaker=name,evidence='本地声纹 · '+str(len(self.votes[row['group']]))+' 个窗口')
        return rows

def archive_spans(samples,cfg):
    # Offline Chinese ASR needs context on both sides of short pauses.
    model=cfg.get('reviewAsr') or cfg.get('asr','')
    wide=len(samples)>=12*RATE and model.startswith(('paraformer','sensevoice'))
    if not wide:
        for a,v in speech.segments(samples,enhance=cfg.get('farGain') and not model.startswith('whisper-')):
            yield a,a+len(v)
        return
    spans=[(a,a+len(v)) for a,v in speech.segments(samples,enhance=cfg.get("farGain",False))]
    if not spans:return
    offset=0
    while offset<len(samples):
        stop=min(offset+18*RATE,len(samples))
        if stop<len(samples):
            lo=stop-6*RATE
            bins=samples[lo:stop].reshape(60,-1)
            stop=lo+int(np.argmin((bins*bins).mean(axis=1)))*1600+800
        active=[(a,b) for a,b in spans if b>offset and a<stop]
        if active:
            yield max(offset,active[0][0]-RATE//2),min(stop,active[-1][1]+RATE//2)
        offset=stop

def aligned(samples,cfg):
    # Cluster on long contexts, then cut VAD segments at speaker changes.
    turns=[]
    if cfg['diarize'] and len(samples)>RATE*3 and all((speech.MODELS/n).is_file() for n in ('segmentation.onnx','speaker.onnx')):
        with speech.segment_lock:turns=speech.diarizer().process(samples).sort_by_start_time()
    def region(start,end):
        cover=defaultdict(int)
        for t in turns:
            overlap=max(0,min(end,int(RATE*t.end))-max(start,int(RATE*t.start)))
            if overlap:cover[t.speaker]+=overlap
        ranks=sorted(cover.items(),key=lambda x:-x[1])
        mixed=len(ranks)>1 and ranks[1][1]>.18*(end-start)
        tag=str(ranks[0][0]) if ranks and ranks[0][1]>.42*(end-start) else ''
        return start,end,tag,mixed
    for offset,stop in archive_spans(samples,cfg):
        start=offset
        for l,r in zip(turns,turns[1:]):
            if l.speaker==r.speaker:continue
            cut=int(RATE*(l.end+r.start)/2)
            if start+RATE*.5<cut<stop-RATE*.5:
                yield region(start,cut)
                start=cut
        yield region(start,stop)

def process(path,track,cfg,people,progress,cloud=None):
    result=[]
    with sf.SoundFile(path) as audio:
        if audio.samplerate!=RATE or audio.channels!=1:raise ValueError('音频规格不匹配')
        total=len(audio)
        def portions():
            if cloud is not None:
                allrows=parse_ali(cloud,total)
                for i,(start,stop,key,text) in enumerate(allrows):
                    overlap=(i and start<allrows[i-1][1]-1600) or (i+1<len(allrows) and stop>allrows[i+1][0]+1600)
                    yield start,stop,key,text,bool(overlap)
                return
            base=0
            while base<total:
                audio.seek(base)
                buf=audio.read(RATE*50,dtype='float32')
                # Put a block boundary in the quietest 100 ms of the last 5s.
                limit=len(buf)
                if base+limit<total:
                    zones=buf[-RATE*5:].reshape(50,-1)
                    limit-=RATE*5-(int(np.argmin((zones*zones).mean(axis=1)))*1600+800)
                for a,b,key,overlap in aligned(buf[:limit],cfg):yield a+base,b+base,('local-'+str(base)+'-'+key if key else ''),None,overlap
                base+=limit
        for a,b,cluster,text,overlap in portions():
            progress(b/max(1,total))
            # File ASR already has text. Only read the waveform for usable voice evidence.
            samples=np.empty(0,dtype='float32')
            if text is None or (cfg['diarize'] and not overlap and b-a>=RATE*1.45):
                audio.seek(a)
                samples=audio.read(b-a if text is None else min(b-a,RATE*16),dtype='float32')
            if text is None:text=speech.transcribe(samples,cfg['language'],cfg['dictionary'],cfg['reviewAsr'] or cfg['asr'])
            else:
                from reminders import correct
                text=correct(text,cfg['dictionary'])
            if not text.strip():continue
            vector=None
            if cloud is not None and cfg['diarize'] and people.known and not overlap and len(samples):
                turns=list(speech.attributed_turns(samples))
                uncertain=len(turns)>1 or any(mixed for _,_,mixed in turns)
                overlap=b-a>len(samples)
            if not overlap and cfg['diarize'] and len(samples)>=RATE*1.45:
                vector=speech.embedding(samples[1600:-1600])
                if cloud is not None and vector is not None and people.known and len(samples)>=3*RATE:
                    # A single file-ASR sentence may join different voices.
                    # Do not extend one speaker's identity across an unverified turn.
                    windows=[speech.embedding(piece) for piece in np.array_split(samples[1600:-1600],max(2,len(samples)//(2*RATE)))]
                    matches=[speech.identify(v,people.known,max(people.threshold,.8) if uncertain else people.threshold)[0] for v in windows]
                    if not all(matches) or len(set(matches))!=1:vector=None
            result.append(people.append(dict(start=a,stop=b,track=track,text=text,overlap=overlap),vector,cluster))
        progress(1)
    return result

def textkey(x):return re.sub('[\\W_]','',x.casefold())
def align(original,proposal):
    # Keep only intervals which can still overlap the next candidate on this track.
    # Order the result like the proposal even if the provider delivered it unsorted.
    by_track=defaultdict(list)
    for line in original:by_track[line['track']].append(line)
    for group in by_track.values():group.sort(key=lambda r:r['start'])
    active=defaultdict(dict);next_idx=defaultdict(int);taken=set()
    pairs=[None]*len(proposal)
    for index in sorted(range(len(proposal)),key=lambda i:proposal[i]['start']):
        row=proposal[index];track=row['track']
        group=by_track[track];window=active[track];pos=next_idx[track]
        while pos<len(group) and group[pos]['start']<row['stop']:
            old=group[pos];window[old['id']]=old;pos+=1
        next_idx[track]=pos
        best=(0,0)
        for i,old in list(window.items()):
            if old['stop']<=row['start']:
                del window[i]
                continue
            duration=min(old['stop'],row['stop'])-max(old['start'],row['start'])
            if duration>0:best=max(best,(duration,i))
        old=window.pop(best[1]) if best[0] else None
        if old:taken.add(old['id'])
        pairs[index]=(row,old)
    return pairs,[r for r in original if r['id'] not in taken]

KEYS=re.compile(r'\d+(?:[.:：]\d+)?[%％]?|(?:下下|下|本)?(?:周|星期)[一二三四五六日天]|(?:明天|后天|今天|明早|今晚)|(?:上午|下午|中午|晚上|凌晨)|(?:百分之)?[零一二三四五六七八九十百千万亿两]+(?:[年月日号点时分天万元台份个]|季度)|百分之[零一二三四五六七八九十百两]+|不再|不必|未完成|未通过|取消|撤回|否决|不同意|不能|无需|不用|暂缓|暂不|延期|不批准|不允许|未确认')
def material_change(before,after):
    if KEYS.findall(before)!=KEYS.findall(after):return '时间、数字或结论有变化，请核对'
    if len(before)>6 and before!=after:
        # A short local change late in a long call must not be hidden by an identical prefix.
        pairs=Counter(zip(before,before[1:]))
        other=Counter(zip(after,after[1:]))
        if 2*sum((pairs&other).values())<.57*(len(before)+len(after)-2):
            return '局部发言差异较大，请人工核对'
    return ''

def reconcile(c,mid,original,proposal,insert,force=False):
    """Keep existing IDs for overlaps. Never remove rows that anchor edits, quotes or actions."""
    revised={x['track'] for x in proposal}
    base=[r for r in original if r['track'] in revised]
    if not proposal or (not base and original and not force):return False,'没有足够的可比语音'
    pairs,removed=align(base,proposal)
    for track in revised:
        before=''.join(textkey(x['text']) for x in base if x['track']==track)
        after=''.join(textkey(x['text']) for x in proposal if x['track']==track)
        if not after:return False,'轨道复核没有返回正文'
        if not before and not base:continue
        if not force and (len(after)<len(before)*.85 or len(after)>max(len(before)*1.4,12)):return False,'识别长度变化较大，请人工对比'
        if not force:
            change=material_change(before,after)
            if change:return False,change
        # Bound expensive comparisons even for repeated verbatim scripts.
        if not force and before[:1000]!=after[:1000] and len(before)>6 and SequenceMatcher(None,before[:1000],after[:1000],autojunk=False).ratio()<.66:
            return False,'录音内容变化较大，请人工对比'
    protected={r[0] for r in c.execute("""select line from items where state!='待核对' or id in (select id from human_items)
        union select line from fixed_names""")}
    protected.update(r[0] for r in c.execute("select line from signal_cards where hidden=1 or target is not null union select target.line from signal_cards sc join items target on target.id=sc.target"))
    protected.update(r[0] for r in c.execute("select evidence from items where evidence is not null"))
    protected.update(r[0] for r in c.execute("select line from event_origin where line is not null"))
    preserved=set()
    for new,old in pairs:
        if old and old['id'] in protected:
            if old['text']!=new['text'] or old['speaker']!=new['speaker']:
                return False,'已有人工确认或关联信息，保留原稿并提供对照'
            preserved.add(old['id'])
    if protected.intersection(r['id'] for r in removed):return False,'保留已有人工确认的发言'
    if removed and any(c.execute('select 1 from event_origin where line=?',(r['id'],)).fetchone() for r in removed):return False,'有关联日程，请保留原稿'
    anchors={r[0] for r in c.execute("select line from marks union select line from live_jobs")}
    if any(r['id'] in anchors for r in removed) or (removed and c.execute("select 1 from messages where mid=?",(mid,)).fetchone()):
        return False,'存在需要保留的收藏或问答引用'
    if not force:
        if any(x['evidence']=='同一编号存在不同声纹' for x in proposal):return False,'同一编号存在不同声纹，请核对'
        for new,old in pairs:
            if not old:continue
            if old['speaker'] and not old['speaker'].startswith('发言人 ') and old['speaker']!='未识别' and new['speaker']!=old['speaker']:
                return False,'已识别姓名发生变化，请核对'
            change=material_change(old['text'],new['text'])
            if change:return False,change
    for old in removed:c.execute('delete from lines where id=?',(old['id'],))
    for row,old in pairs:
        if old and old['id'] not in preserved:c.execute("delete from items where line=?",(old['id'],))
    for row,old in pairs:
        if old and old['id'] in preserved:
            row['id']=old['id']
            c.execute("update lines set start=?,stop=? where id=?",(row['start'],row['stop'],old['id']))
            continue
        line=insert(mid,row['track'],row['start'],row['stop'],row['text'],speaker=row['speaker'],connection=c,replace_id=old['id'] if old else None)
        c.execute('update lines set score=? where id=?',(row['score'],line))
        row['id']=line
    return True,'原始逐字稿已保留，可在复核中对照'

class Review:
    def __init__(self,db,profiles,audio_path,insert,done,active):
        self.db=db;self.profiles=profiles;self.path=audio_path;self.insert=insert;self.done=done;self.active=active
    def start(self,mid,cloud=None,track=None,manual=True):
        with self.db() as c:
            c.execute('begin immediate')
            cfg=engine.settings(c)
            if cloud is None and cfg.get('cloudReview'):
                cloud_audio.private(c,cfg)
            m=c.execute('select status from meetings where id=?',(mid,)).fetchone()
            if not m or m[0] not in (('已整理','已中断') if manual else ('录制中','已暂停','收尾中','转写中')):raise ValueError('会议不在可复核状态')
            names=dict(c.execute('select track,name from participant_tracks where mid=?',(mid,)))
            if names:
                if cloud is not None:raise ValueError('独立人声轨仅使用本机转写')
                cfg['cloudReview']=False
            if not names and not manual and not cfg['reviewAudio']:return False
            if cloud is not None and track not in tracks:raise ValueError('请指定原始音轨')
            paths={t:self.path(mid,t) for t in tracks if (cloud is None or track==t) and self.path(mid,t).is_file()}
            if names and set(names)!=set(paths):raise ValueError("独立录音不完整")
            if not paths:raise ValueError('未找到对应的录音文件')
            original=[dict(x) for x in c.execute('select * from lines where m=? order by start,id',(mid,))]
            c.execute("""insert into rereads(mid,original,source,phase) values(?,?,?,'处理中') on conflict(mid) do update set
                phase='处理中',progress=0,source=excluded.source,detail='',proposal='[]'""",
                (mid,json.dumps(original,ensure_ascii=False),'阿里云 · '+track if cloud is not None else ('云端 · 全轨' if cfg.get('cloudReview') else '本机 · 全轨')))
            c.execute("update meetings set status='复核中' where id=?",(mid,))
            known=self.profiles(c);stamp=engine.snapshot(c,mid)
        threading.Thread(target=self.run,args=(mid,paths,original,cfg,known,stamp,cloud),daemon=True).start()
        return True
    def run(self,mid,paths,original,cfg,known,stamp,cloud):
        try:
            with mutex:
                people=People(known,cfg['threshold'])
                proposed=[];last=0
                remote=cloud is None and cfg.get('cloudReview') and cloud_audio.streaming(cfg)
                local=cfg['reviewAsr'] or cfg['asr']
                if not speech.model_store.ready(local) and speech.model_store.ready('sensevoice'):
                    cfg['reviewAsr']=local='sensevoice'
                fallback=False
                if cloud is None and not remote and not speech.model_store.ready(local):
                    raise ValueError('尚未安装本机复核模型，保留实时原稿，未上传录音')
                with self.db() as conn:
                    names=dict(conn.execute('select track,name from participant_tracks where mid=?',(mid,)))
                def report(fraction):
                    nonlocal last
                    while self.active():time.sleep(.25)
                    pct=int(fraction*99)
                    if pct>last:
                        with self.db() as c:c.execute("update rereads set progress=? where mid=?",(pct,mid))
                        last=pct

                pending=paths.items()
                if names:
                    proposed=isolated_tracks.decode(paths,names,cfg,report)
                    pending=()
                for i,(t,path) in enumerate(pending):
                    def progress(fraction):
                        report((i+fraction)/len(paths))
                    result=cloud
                    if remote:
                        def check():
                            with self.db() as conn:
                                now=engine.settings(conn)
                                if any(now[k]!=cfg[k] for k in ('cloudReview','cloudAudio','audioConsent','audioURL','audioAppId','fileModel')):
                                    raise ValueError('已更改复核设置')
                        try:
                            result=file_speech.full(path,cfg,check)
                            with sf.SoundFile(path) as audio:
                                if not parse_ali(result,len(audio)):raise ValueError('无有效转写')
                        except Exception:
                            if not speech.model_store.ready(local):raise ValueError('云端文件转写失败，无本地复核模型，原稿已保留')
                            fallback=True
                            result=None
                    proposed.extend(process(path,t,cfg,people,progress,result))
                if not names:people.resolve(proposed)
                proposed.sort(key=lambda v:v['start'])
            with self.db() as c:
                c.execute("begin immediate")
                if engine.snapshot(c,mid)!=stamp or known!=self.profiles(c):raise ValueError('原稿或声纹库已变更，请重新复核')
                missing={x['track'] for x in original if x['track'] in paths}-{x['track'] for x in proposed}
                if missing:raise ValueError('部分音轨无有效语音，已保留实时原稿')
                if not proposed:raise ValueError('未识别到有效语音，实时原稿已保留')
                c.execute("update rereads set basis=? where mid=?",(stamp+hashlib.sha256(b''.join(bytes(r['vector'])+r['name'].encode() for r in known)).hexdigest(),mid))
                approved,detail=(False,'请核对编号、音轨和姓名后采用') if cloud is not None else reconcile(c,mid,original,proposed,self.insert)
                if fallback:
                    detail='云端不可用，已用本地模型复核。'+detail
                    c.execute("update rereads set source='本地兜底 · 全轨' where mid=?",(mid,))
                phase='已采用' if approved else '待核对'
                c.execute("update rereads set phase=?,progress=100,proposal=?,detail=? where mid=?",(phase,json.dumps(proposed,ensure_ascii=False),detail,mid))
                briefcase.event(c,mid,'会后复核',phase+' · '+str(len(proposed))+' 段')
        except Exception as exc:
            with self.db() as c:
                c.execute("update rereads set phase='未采用',detail=? where mid=?",((str(exc)[:130] if isinstance(exc,ValueError) else '复核异常，已保留原稿'),mid))
        finally:
            with self.db() as c:
                has_text=c.execute('select 1 from lines where m=? limit 1',(mid,)).fetchone()
            self.done(mid,'已整理' if has_text else '已中断')
