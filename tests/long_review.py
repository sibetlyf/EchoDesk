import sys,os
from pathlib import Path
sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'tests')]
from long_meeting import *
import review,engine
for i in range(2):
 x,rows,ref=load(i)
 cutoff=len(x)//3
 prof=[]
 for n in sorted(set(r[2] for r in rows)):
  clips=[(b-a,a,b) for a,b,name,t in rows if name==n and b<=cutoff and b-a>=20000 and truth(rows,a,b)==n]
  for _,a,b in sorted(clips,reverse=True)[:4]:
   v=s.embedding(x[a:b])
   if v is not None:prof.append(dict(name=n,vector=v.tobytes()))
 print(i,'profiles',len(set(p['name'] for p in prof)),len(prof),flush=True)
 for diarize in (True,False):
  p=review.People(prof,.52)
  t=time.monotonic()
  cfg=dict(engine.DEFAULTS,diarize=diarize,asr='paraformer-zh-2023-09-14',reviewAsr='',farGain=True,language='zh')
  result=p.resolve(review.process(sorted(base.glob('*.wav'))[i],'system',cfg,p,lambda v:None))
  pred=clean(''.join(r['text'] for r in result))
  g=w=u=0
  for r in result:
   a,b=r['start'],r['stop']
   if a>=cutoff and (n:=truth(rows,a,b)):
    if r['speaker']==n:g+=1
    elif r['speaker'] in {v['name'] for v in prof}:w+=1
    else:u+=1
  print(i,diarize,'seconds',round(time.monotonic()-t,2),'errors',errors(ref,pred),'ref',len(ref),'good wrong reject',g,w,u,flush=True)
  (base/f'review-{diarize}-{i}.json').write_text(json.dumps([[r['start'],r['stop'],r['speaker'],r['text']] for r in result],ensure_ascii=False),encoding='utf8')
