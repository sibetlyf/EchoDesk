"""Onboarding uses the production extractor and schema on a disposable connection."""
import sqlite3,json
from contextlib import closing,nullcontext
import minutes,radar,briefcase

def setup(c):
    c.executescript("""
    create table if not exists onboarding(id integer primary key check(id=1),dismissed integer not null);
    insert or ignore into onboarding select 1,
       exists(select 1 from meetings) or exists(select 1 from preferences)
       or exists(select 1 from notes) or exists(select 1 from calendar) or exists(select 1 from voices);
    """)

def sample(init,add_line,preview=None):
    with closing(sqlite3.connect(':memory:')) as c:
        c.row_factory=sqlite3.Row
        c.execute('pragma foreign_keys=on')
        init(lambda:nullcontext(c))
        c.execute("insert into preferences(id,settings) values(1,?)",(json.dumps(dict(provider='rules')),))
        if preview:
            c.execute("insert into meetings(id,title,status) values('before','星河验收方案','已整理')")
            add_line('before','text',0,64000,'决定首批邀请 30 位用户。',speaker='林遥',connection=c)
        mid='example'
        c.execute("insert into meetings(id,title,status) values(?,'星河 · 上线评审','录制中')",(mid,))
        nid=c.execute("insert into notes(title,body) values('星河验收方案','首批邀请 30 位用户，周五回收体验反馈。')").lastrowid
        briefcase.share(c,nid,True)
        sample=[
            ('林遥','参考之前的《星河验收方案》，决定本周五开放首批体验。'),
            ('陈可','我负责周四提交星河测试报告。'),
            ('陈可','星河测试报告已完成百分之七十。'),
            ('林遥','明天下午三点开星河复盘会。')]
        for n,(actor,text) in enumerate(sample):
            add_line(mid,'text',n*80000,n*80000+70000,text,speaker=actor,connection=c)
        rows=[dict(x) for x in c.execute('select * from lines where m=? order by start',(mid,))]
        if preview:
            history=minutes.recall(c,mid,rows) if preview['recall'] else []
            body,audit=minutes.assemble(c,mid,rows,preview,'',history)
            return dict(body=body,audit=audit)
        cards=radar.cards(c,mid)
        task=dict(c.execute("select * from items where kind='待办'").fetchone())
        body,_=minutes.assemble(c,mid,rows,dict(format='custom',template='## 确认决策\n## 行动项\n| 任务 | 负责人 | 截止 | 进度 |'),'',[])
        return dict(title='星河 · 上线评审',lines=rows,cards=cards,task=task,body=body)
