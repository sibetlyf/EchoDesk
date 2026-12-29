import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from long_meeting import *
for i in (0,1):
 x,rows,ref=load(i)
 for kind in ['join','wide']:
  start=time.monotonic()
  spans=[]
  for a,v in s.segments(x,True):
   b=min(len(x),a+len(v))
   if spans and a-spans[-1][1]<16000*.88 and b-spans[-1][0]<16000*16:spans[-1][1]=b
   else:spans.append([a,b])
  if kind=='wide':
   spans=[]
   a=0
   while a<len(x):
    b=min(a+16000*18,len(x))
    if b<len(x):
     b-=16000*6
     b+=int(np.argmin(np.square(x[b:b+16000*6].reshape(60,-1)).mean(1)))*1600+800
    spans.append([a,b]);a=b
  out=[]
  for a,b in spans:
   v=x[a:b]
   t=s.transcribe(v,'zh','','paraformer-zh-2023-09-14')
   out.append([a,b,'未识别',t])
  pred=clean(''.join(q[3] for q in out))
  print(i,kind,len(spans),len(pred),errors(ref,pred),round(time.monotonic()-start,2),flush=True)
  (base/f'{kind}-{i}.json').write_text(json.dumps(out),encoding='utf8')
