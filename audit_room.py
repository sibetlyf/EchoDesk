"""Evidence reader and deterministic policy replay. No network or model inference."""
import re
from datetime import datetime
import briefcase, harness, engine, radar, followup, reminders


def glossary(c,cfg):
    rules={}
    if cfg['recall'] and cfg['knowledge']:
        for row in c.execute("""select n.body from library b join notes n on n.id=b.nid
                where instr(n.body,'术语') order by n.updated desc,n.id desc limit 100"""):
            for a,b in re.findall(r'(?m)^ *术语[：:] *([^=\n]{2,40})=([^=\n]{1,48})$',row[0][:100000]):
                if a.strip() and b.strip():rules.setdefault(a.strip(),b.strip())
                if len(rules)>=256:break
            if len(rules)>=256:break
    return '\n'.join(k+'='+v for k,v in rules.items())+'\n'+cfg.get('dictionary','')


def replay(c,mid,cfg):
    if not harness.enabled(c,mid,cfg):raise ValueError('请先恢复 Agent')
    if cfg['suggestOnly']:return '当前仅建议，未写入'
    tasks=events=links=0
    if cfg['autoTasks']:
        rows=c.execute("""select distinct l.id,l.text,l.speaker from lines l join items i on l.id=i.line
            where l.m=? and i.kind='待办' and i.state='待核对'""",(mid,)).fetchall()
        for r in rows:tasks+=radar.confirm_tasks(c,cfg,mid,r['id'],r['speaker'],r['text'])
    for r in c.execute("""select s.*,l.text,l.speaker from signal_cards s join lines l on s.line=l.id
        where s.mid=? and s.hidden=0 and s.event is null and s.kind in ('日程建议','进度待关联') order by s.id""",(mid,)).fetchall():
        if r['kind']=='进度待关联':
            if not cfg['autoProgress'] or radar.UNCERTAIN.search(r['text']):continue
            hit=followup.match(c,mid,r['line'],r['speaker'],r['text'],cfg['recall'])
            if hit:
                links+=c.execute("update or ignore signal_cards set kind='任务进度',label=?,target=? where id=?",(hit['text'],hit['id'],r['id'])).rowcount
            continue
        if not cfg['agendaCapture'] or radar.UNCERTAIN.search(r['text']):continue
        try:due=datetime.fromisoformat(r['value'])
        except ValueError:continue
        if due.tzinfo or due<=datetime.now():continue
        if c.execute("""select 1 from calendar where state in ('已计划','会议提及')
            and abs(strftime('%s',due)-strftime('%s',?))<1800""",(r['value'],)).fetchone():continue
        event=c.execute("insert into calendar(title,due,url,state,auto,mid) values(?,?,'','会议提及',0,?)",(r['label'],r['value'],mid)).lastrowid
        c.execute('insert into event_origin values(?,?,?)',(event,mid,r['line']))
        c.execute("update signal_cards set kind='日程',event=? where id=?",(event,r['id']))
        events+=1
    result=f'确认 {tasks} 项待办 · 关联 {links} 条进度 · 新增 {events} 场日程'
    briefcase.event(c,mid,'重新审核',result)
    return result


def read(c,mid,cfg):
    context=briefcase.context(c,mid) if cfg['recall'] and cfg['knowledge'] else dict(docs=[],tasks=[])
    def rows(sql,*args):return [dict(x) for x in c.execute(sql,args)]
    memory=rows("""select l.m,l.id,l.text,m.title,l.start from agent_pins p join lines l on l.id=p.line
        join meetings m on m.id=l.m order by l.m=? desc,l.id desc limit 80""",mid) if cfg['recall'] else []
    history=rows("""select l.m,l.id,l.text,l.start,m.title from report_plan r,
        json_each(r.spec,'$.history') h join lines l on l.id=h.value join meetings m on m.id=l.m
        where r.mid=? and m.status='已整理'""",mid) if cfg['recall'] else []
    decisions=rows("""select i.text,i.kind,i.owner,i.due,i.state,l.id,l.start from lines l join items i on i.line=l.id
        where l.m=? and i.state!='已忽略' order by l.start desc,i.id desc limit 80""",mid)
    dictionary=glossary(c,cfg)
    fixes=[]
    if dictionary.strip():
        for r in c.execute("select id,text,start from lines where m=? order by start",(mid,)):
            value=reminders.correct(r['text'],dictionary)
            if value!=r['text']:fixes.append(dict(r,corrected=value))
            if len(fixes)>=40:break
    return dict(cards=radar.cards(c,mid),memory=memory,history=history,items=decisions,docs=context['docs'],
                tasks=context['tasks'],fixes=fixes,log=rows("select step,detail,created from agent_events where mid=? order by id desc limit 24",mid),
                prior=rows("select phase,substr(body,1,3000) as body from reports where mid=?",mid))
