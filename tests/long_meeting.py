"""Full AliMeeting Eval, first far channel. Never log words or biometrics."""
from pathlib import Path
import json,sys,time,re,os,tempfile
import numpy as np,soundfile as sf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import speech as s
from meeting_bench import clean
base=Path('.scratch/long122')

def load(i):
    p=sorted(base.glob('*.wav'))[i]
    x,sr=sf.read(p,dtype='float32')
    assert sr==16000 and x.ndim==1
    path=base/(p.stem.split('_MS')[0]+'.TextGrid')
    rows=[]
    for tier in path.read_text('utf-8-sig').split('class = "IntervalTier"')[1:]:
        name=re.search('name = "([^"]+)"',tier)[1]
        for a,b,t in re.findall(r'xmin = ([\d.]+)\s+xmax = ([\d.]+)\s+text = "([^"]*)"',tier):
            if clean(t):rows.append((int(float(a)*sr),int(float(b)*sr),name,t))
    rows.sort()
    return x,rows,clean(''.join(r[3] for r in rows))

def errors(a,b):
    # Bit-parallel Levenshtein, unit insertion, deletion and substitution costs.
    if not a:return len(b)
    eq={}
    for i,ch in enumerate(a):eq[ch]=eq.get(ch,0)|(1<<i)
    pv,mv,score,top=~0,0,len(a),1<<(len(a)-1)
    for ch in b:
        e=eq.get(ch,0)
        x=e|mv
        y=(((e&pv)+pv)^pv)|e
        ph=mv|~(y|pv)
        mh=pv&y
        score+=bool(ph&top)-bool(mh&top)
        ph=(ph<<1)|1
        pv=(mh<<1)|~(x|ph)
        mv=ph&x
    return score

def truth(rows,a,b):
    overlap={}
    for l,r,n,t in rows:
        if l>=b:break
        if r>a:overlap[n]=overlap.get(n,0)+min(r,b)-max(l,a)
    if len(overlap)==1 and sum(overlap.values())>=.65*(b-a):return next(iter(overlap))

def bench(i):
    x,rows,ref=load(i)
    cutoff=len(x)//4
    print('sample',i,'sec',len(x)/16000,'ref',len(ref),'speakers',len(set(r[2] for r in rows)),flush=True)
    profiles=[]
    for n in sorted(set(r[2] for r in rows)):
        clips=[(b-a,a,b) for a,b,name,t in rows if name==n and b<=cutoff and b-a>=32000 and truth(rows,a,b)==n]
        for _,a,b in sorted(clips,reverse=True)[:3]:
            v=s.embedding(x[a:b])
            if v is not None:profiles.append(dict(name=n,vector=v.tobytes()))
    print('enrolled',len(set(p['name'] for p in profiles)),len(profiles),flush=True)
    for model in ('paraformer-zh-2023-09-14','sensevoice'):
        start=time.perf_counter()
        good=wrong=reject=0
        out=[]
        for off,part in s.segments(x,enhance=True):
            for j,audio,mixed in s.attributed_turns(part):
                a=off+j;b=a+len(audio)
                text=s.transcribe(audio,'zh','',model)
                label=None
                if model!='sensevoice':
                    label,score=s.identify(None if mixed else s.embedding(audio),profiles)
                    if a>=cutoff and (who:=truth(rows,a,b)):
                        if not label:reject+=1
                        elif label==who:good+=1
                        else:wrong+=1
                out.append([a,b,label or '未识别',text])
        pred=clean(''.join(r[-1] for r in out))
        print(model,'chunks',len(out),'seconds',round(time.perf_counter()-start,2),'errors',errors(ref,pred),'ref',len(ref),'good wrong reject',good,wrong,reject,flush=True)
        (base/f'{model}-{i}.json').write_text(json.dumps(out,ensure_ascii=False),encoding='utf8')
if __name__=='__main__':
    for i in range(2):bench(i)
