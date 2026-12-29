"""Replay public ASR outputs against a disposable production database; only print counts."""
import sys,os,time,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from long_meeting import base

def run():
    import app,engine,harness,harness_tools,minutes
    app.init()
    import vault
    with tempfile.TemporaryDirectory() as working:
        root=Path(working)
        with app.db() as c:
            nid=c.execute("insert into notes(title,body) values('来源','内容')").lastrowid
        scene=dict(a=[dict(src=str(nid)),dict(src='999999')],edges=[],ink=[])
        request=dict(action='studio',id=nid,value=scene,version=0)
        vault.process(app.db,root,request)
        try:vault.process(app.db,root,request)
        except ValueError as exc:assert '其他窗口' in str(exc)
        else:raise AssertionError('stale canvas saved')
        vault.restore(app.db,root,vault.backup(app.db,root,True))
        with app.db() as c:
            fresh,value=c.execute('select nid,value from studios order by nid desc limit 1').fetchone()
            assert fresh!=nid and json.loads(value)['a']==[dict(src=str(fresh)),{}]
            c.execute('delete from notes where id in (?,?)',(nid,fresh))
        print('STUDIO SNAPSHOT PASS')
    for model in ('paraformer-zh-2023-09-14','sensevoice-raw','paraformer-v2','fun-asr','fire-red-raw','cloud','review-True'):
        for i in range(2):
            f=base/f'{model}-{i}.json'
            if not f.exists():continue
            rows=json.loads(f.read_text('utf8'))
            if rows[-1][1]/16000< (1560 if i==0 else 2050):continue
            mid=model+str(i)
            start=time.perf_counter()
            with app.db() as c:
                cfg=engine.configure(c,dict(provider='rules',archive=True,knowledge=True,recall=True,autoTasks=False),True)
                c.execute('insert into meetings(id,title,status) values(?,?,?)',(mid,'公开讨论 '+str(i),'录制中'))
                for a,b,n,t in rows:
                    if t.strip():app.add_line(mid,'system',a,b,t,speaker=n,connection=c)
                c.execute("update meetings set status='已整理' where id=?",(mid,))
                c.execute('update agent_runs set due=0')
            harness.tick(app.agent,True)
            with app.db() as c:
                config=app.agent.config(c)
                stamp=engine.snapshot(c,mid)+'/test'
                c.execute("insert or replace into reports values(?,'整理中','',?)",(mid,stamp))
            app.agent.process(mid,stamp,config)
            harness.tick(app.agent,False)
            with app.db() as c:
                report=c.execute('select phase,length(body) from reports where mid=?',(mid,)).fetchone()
                counts=c.execute("select i.kind,count(*) from items i join lines l on l.id=i.line where l.m=? group by i.kind",(mid,)).fetchall()
                progress=c.execute("select count(*) from signal_cards where mid=? and kind='任务进度'",(mid,)).fetchone()[0]
                notes=c.execute('select count(*) from publications where mid=?',(mid,)).fetchone()[0]
                hist=json.loads(c.execute('select spec from report_plan where mid=?',(mid,)).fetchone()[0])['history']
                runs=c.execute("select trace from agent_runs where mid=?",(mid,)).fetchall()
                print(model,i,tuple(report),'items',dict(counts),'progress',progress,'notes',notes,'history',len(hist),'DSH',sum(y['runtime']=='DSH' for x in runs for y in json.loads(x[0])),'sec',round(time.perf_counter()-start,2),flush=True)
                assert not c.execute("select 1 from agent_runs where mid=? and phase like '失败%'",(mid,)).fetchone()
                assert report[0]=='已整理' and report[1]>0 and notes==1

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['MEETING_DATA']=tmp
        run()
