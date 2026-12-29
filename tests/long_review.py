import sys,os
from pathlib import Path
sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'tests')]
from long_meeting import *
import review,engine
def benchmark(i,models=(True,False)):
 x,rows,ref=load(i)
 cutoff=len(x)//3
 prof=[]
 for n in sorted(set(r[2] for r in rows)):
  clips=[(b-a,a,b) for a,b,name,t in rows if name==n and b<=cutoff and b-a>=20000 and truth(rows,a,b)==n]
  for _,a,b in sorted(clips,reverse=True)[:4]:
   v=s.embedding(x[a:b])
   if v is not None:prof.append(dict(name=n,vector=v.tobytes()))
 print(i,'profiles',len(set(p['name'] for p in prof)),len(prof),flush=True)
 for model in models:
  payload=None
  if isinstance(model,str):
   saved=json.loads((base/f'{model}-{i}.json').read_text('utf8'))
   sentences=[dict(begin_time=a//16,end_time=b//16,speaker_id=k,text=t) for a,b,k,t in saved]
   payload=dict(transcripts=[dict(sentences=sentences)])
  p=review.People(prof,.52)
  t=time.monotonic()
  cfg=dict(engine.DEFAULTS,diarize=bool(model),asr='paraformer-zh-2023-09-14',reviewAsr='',farGain=True,language='zh')
  result=p.resolve(review.process(sorted(base.glob('*.wav'))[i],'system',cfg,p,lambda v:None,cloud=payload))
  pred=clean(''.join(r['text'] for r in result))
  g=w=u=0
  for r in result:
   a,b=r['start'],r['stop']
   if a>=cutoff and (n:=truth(rows,a,b)):
    if r['speaker']==n:g+=1
    elif r['speaker'] in {v['name'] for v in prof}:w+=1
    else:u+=1
  print(i,model,'seconds',round(time.monotonic()-t,2),'errors',errors(ref,pred),'ref',len(ref),'good wrong reject',g,w,u,flush=True)
  (base/f'review-{model}-{i}.json').write_text(json.dumps([[r['start'],r['stop'],r['speaker'],r['text']] for r in result],ensure_ascii=False),encoding='utf8')

if __name__=='__main__':
 for i in range(2):
  benchmark(i,('paraformer-v2','fun-asr') if '--cloud-results' in sys.argv else (True,False))
