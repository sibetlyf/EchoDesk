"""Large local meeting: fixture data only, no service or model calls."""
from pathlib import Path
import tempfile,os,sys,time,statistics
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
def timed(fn,n=5):
    times=[]
    for _ in range(n):
        start=time.perf_counter()
        result=fn()
        times.append((time.perf_counter()-start)*1000)
    return result,round(statistics.median(times),2)
with tempfile.TemporaryDirectory() as tmp:
    os.environ['MEETING_DATA']=tmp
    import app,review,radar,briefcase
    app.init()
    mid='c'*32
    with app.db() as c:
        c.execute("insert into meetings(id,title,status) values(?,'长会议','录制中')",(mid,))
        c.executemany("insert into lines(m,track,start,stop,speaker,text) values(?,'system',?,?,'周琪',?)",
            ((mid,48000*i,48000*i+41000,'第'+str(i)+'项是验收清单，交付之前核对测试结果和计划。') for i in range(3600)))
        c.executemany("insert into items(line,kind,text,owner) values(?,'待办',?,'周琪')",((i,'交付第'+str(i)+'个项目') for i in range(1,3600,4)))
        c.executemany("insert into notes(title,body) values(?,?)",(('人工记录 '+str(i),('这是用于模拟历史记录及其内容的笔记段落，演练数据不属于实际用户。'+str(i)+'\n')*85) for i in range(400)))
        c.execute("update notes set body=body||'北斗增压阀验收条件为连续运行四十八小时' where id=1")
        c.execute("insert into library select id,'手动' from notes")
        rows=app.rows(c,'select * from lines where m=? order by start,id',(mid,))
        result,elapsed=timed(lambda:review.align(rows,rows),1)
        assert not result[1] and len(result[0])==3600
        print('aligned 3600',elapsed,'ms',flush=True)
        query='上次文档提到的北斗增压阀验收条件是什么'
        docs,elapsed=timed(lambda:briefcase.docs(c,query,mid,4),3)
        print('document lookup',elapsed,'ms', [x['id'] for x in docs],flush=True)
        assert docs and docs[0]['id']==1
        _,elapsed=timed(lambda:radar.route(c,mid,3600,'周琪',query),10)
        print('route',elapsed,'ms',flush=True)
        c.execute("update items set text='我负责周五提交星河测试报告' where id=1")
        import followup
        item,elapsed=timed(lambda:followup.match(c,mid,3600,'周琪','星河测试报告进度达到75%',True),20)
        assert item and item['id']==1
        print('earliest task of 900',elapsed,'ms',flush=True)
        import reply_context,engine
        cfg=engine.settings(c)
        c.execute("update lines set text='星河版本确定周五发布。' where id=1")
        query_row=dict(m=mid,id=3600,text='小林，星河版本什么时候发布？')
        answer,elapsed=timed(lambda:reply_context.lookup(c,query_row,cfg),40)
        assert answer['ref']==1 and '周五' in answer['answer'],answer
        print('earliest matching line of 3600',elapsed,'ms',flush=True)
        c.execute("insert into reply_search(reply_search,rank) values('integrity-check',1)")
    client=app.app.test_client()
    def fetch(extra=''):
        r=client.get('/api/state?id='+mid+extra,base_url='http://127.0.0.1:'+str(app.PORT),headers={'X-Session':app.TOKEN})
        assert r.status_code==200,r.data[:150]
        return r
    first,elapsed=timed(fetch,3)
    print('full',len(first.data),'bytes',elapsed,'ms',flush=True)
    cursor=first.get_json().get('cursor')
    if cursor:
        steady,elapsed=timed(lambda:fetch('&since='+cursor))
        print('steady',len(steady.data),'bytes',elapsed,'ms',flush=True)
        assert 'notes' not in steady.get_json() and len(steady.data)<10000
        app.add_line(mid,'system',1000,17500,'随口补充一条')
        extra,elapsed=timed(lambda:fetch('&since='+cursor))
        print('increment',len(extra.data),'bytes',elapsed,'ms',flush=True)
        assert len(extra.get_json()['newLines'])==1 and len(extra.data)<15000
        print('SCALE PASS')
