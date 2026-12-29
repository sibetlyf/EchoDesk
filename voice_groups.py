"""Local, opt-in voice enrollment from track-scoped meeting turns."""
import hashlib,json
from collections import defaultdict
import numpy as np
import soundfile as sf
import speech
from isolated_tracks import TRACKS

RATE=16000
def candidates(c,mid,path):
    meeting=c.execute('select status from meetings where id=?',(mid,)).fetchone()
    if not meeting or meeting[0] not in ('已整理','已中断'):raise ValueError('请等待录音封存和复核结束')
    review=c.execute("select phase,proposal from rereads where mid=?",(mid,)).fetchone()
    raw=[]
    if review and review[0] in ('已采用','待核对'):
        raw=json.loads(review[1] or '[]')
    if not raw:
        raw=[dict(r) for r in c.execute("select * from lines where m=? and track!='text' order by start,id",(mid,))]
    tracks={}
    bins=defaultdict(list)
    for row in raw:
        t=row['track']
        if t not in TRACKS:continue
        if t not in tracks:
            f=path(mid,t)
            tracks[t]=str(f.stat().st_mtime_ns) if f.is_file() else ''
        if tracks[t]:bins[t].append(row)
    stamp=hashlib.sha256(json.dumps([mid,tracks,raw],sort_keys=True).encode()).hexdigest()
    groups={}
    for t,rows in bins.items():
        rows.sort(key=lambda r:r['start'])
        previous=0
        for i,r in enumerate(rows):
            a,b=r['start'],r['stop']
            overlap=a<previous or i+1<len(rows) and b>rows[i+1]['start']
            previous=max(previous,b)
            if overlap or r.get('overlap') or b-a<2.2*RATE or a<0:continue
            label=r.get('speaker') or ''
            if r.get('cluster') is not None:
                group='编号 '+str(r['cluster'])
            elif r.get('group') is not None:
                group='发言人 '+str(r['group']+1)
            elif label and label!='未识别':group=label
            else:continue
            token=hashlib.sha256((stamp+t+group).encode()).hexdigest()
            entry=groups.setdefault(token,dict(id=token,track=t,label=group,clips=[]))
            entry['clips'].append(dict(start=a,stop=min(a+12*RATE,b),text=r['text'][:95]))
    for entry in groups.values():
        entry['clips'].sort(key=lambda r:r['start']-r['stop'])
        entry['clips']=entry['clips'][:8]
    return groups

def read(path,clip):
    with sf.SoundFile(path) as f:
        if f.channels!=1 or f.samplerate!=RATE or clip['stop']>len(f):raise ValueError('片段与音轨不符')
        f.seek(clip['start'])
        return f.read(clip['stop']-clip['start'],dtype='float32')

def extract(path,clips,threshold):
    vectors=[]
    for clip in clips:
        samples=read(path,clip)
        turns=list(speech.attributed_turns(samples))
        if len(turns)!=1 or turns[0][2]:continue
        try:v=speech.voiceprint(samples)
        except ValueError:continue
        if len(samples)>=4*RATE:
            parts=[speech.embedding(x) for x in np.array_split(samples,len(samples)//(2*RATE))]
            if any(p is None or p@v<.50 for p in parts):continue
        vectors.append(v)
    if not vectors:raise ValueError('没有足够清晰的单人语音，请换一段或单独录制')
    # Reject conflicting voices instead of averaging them into a new identity.
    matrix=np.stack(vectors)
    similarities=matrix@matrix.T
    if np.min(similarities)<max(.56,threshold):raise ValueError('所选片段声纹不一致，请试听后只保留同一个人的片段')
    return vectors[int(similarities.mean(axis=1).argmax())],len(vectors)
