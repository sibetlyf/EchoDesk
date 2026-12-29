import json,time,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import readable,punctuation
base=Path('.scratch/long122')
with tempfile.TemporaryDirectory() as tmp:
    punctuation.model_path=Path(tmp)/'test.onnx'
    with open(sys.argv[1],'rb') as f:
        assert punctuation.start(f)['ready']
    for i in ([1] if '--second' in sys.argv else range(2)):
        src=json.loads((base/f'review-True-{i}.json').read_text('utf8'))
        rows=[dict(id=j,text=t) for j,(_,_,_,t) in enumerate(src)]
        start=time.monotonic()
        edited=readable.revise(rows,None)
        assert len(edited)==len(rows)
        count=sum(a['text']!=b['text'] for a,b in zip(rows,edited))
        commas=sum('，' in b['text'] for b in edited)
        print('reading',i,len(rows),count,commas,round(time.monotonic()-start,2),flush=True)
        assert commas>0

        if '--qwen' in sys.argv:
            import engine
            cfg=dict(provider='bundled',model='qwen2.5:1.5b')
            count=[0]
            def model(prompt,data):
                keys=list(json.loads(data))
                count[0]+=len(keys)
                return engine.chat(cfg,prompt,data,1500,structure=dict(type='object',properties={k:dict(type='string') for k in keys},required=keys,additionalProperties=False))
            start=time.monotonic()
            polished=readable.revise(rows,model)
            print('AI',i,'input rows',count[0],'accepted changes',sum(x['method']=='AI 整理' for x in polished),'seconds',round(time.monotonic()-start,2),flush=True)
