"""Bounded retrieval of verifiable answers from meeting evidence, never a speech grant."""
import re
from analysis_engine import TIME,CLOCK
import passages,followup

ASK=re.compile(r'谁|什么|多少|何时|哪|吗|几[点时号天成]|怎么|请问|能否|是否|[?？]')
QUESTION=re.compile(r'到底|大概|计划在|请问|请你|麻烦|帮我|说一下|告诉我|上次|之前|目前|现在|最新|项目|文档|提到|资料|那份|帮忙|是由|是什么|什么时候|怎么样了|怎么样|怎么|多少|何时|哪天|哪位|哪个|谁来|是谁|由谁|谁|负责人|负责|什么|到哪|进度|进展|完成了|完成|已经|怎样|截止日期|截止|期限|安排在|交付日期|日期|时间|定在|提交|了吗|了没|了吗|几号|几点|百分之几|还有|可以|是否|能否|[的了啊呢吗呀么在是由到有]')
UNCERTAIN=re.compile(r'如果|可能|预计|也许|暂定|取消|尚未|还没|没定|不再|未确定|待定|待确认|建议|希望|争取|改期|原计划|不要|不确定|听说|据说')
DATES=re.compile(TIME.pattern+'|'+CLOCK.pattern+r'|\d{1,3}%|百分之[一二三四五六七八九十百零两]+')
SHORT={'发布','上线','测试','方案','提交','报告','交付','开发','评审','安排','周会','计划','工作','客户','项目','问题','会议','处理'}
EMPTY='没有充分依据，建议现场确认。'

def setup(c):
    c.executescript("""
    create virtual table if not exists reply_search using fts5(
       text,content='lines',content_rowid='id',tokenize='trigram');
    create trigger if not exists reply_index_add after insert on lines begin
        insert into reply_search(rowid,text) values(new.id,new.text);
    end;
    create trigger if not exists reply_index_remove before delete on lines begin
        insert into reply_search(reply_search,rowid,text) values('delete',old.id,old.text);
    end;
    create trigger if not exists reply_index_edit after update of text on lines when old.text is not new.text begin
        insert into reply_search(reply_search,rowid,text) values('delete',old.id,old.text);
        insert into reply_search(rowid,text) values(new.id,new.text);
    end;
    create table if not exists answer_context(
      line integer primary key references live_jobs(line) on delete cascade,
      mode text not null,ms integer not null,
      task integer references items(id) on delete cascade,card integer references signal_cards(id) on delete cascade,
      other integer references lines(id) on delete cascade);
    create index if not exists answer_task on answer_context(task);
    create index if not exists answer_card on answer_context(card);
    create index if not exists answer_other on answer_context(other);
    create trigger if not exists answer_other_delete before delete on lines begin
      delete from live_jobs where line in (select line from answer_context where other=old.id);
    end;
    create trigger if not exists answer_other_edit before update of speaker,text on lines begin
      delete from live_jobs where line in (select line from answer_context where other=old.id);
    end;
    create trigger if not exists answer_task_delete before delete on items begin
      delete from live_jobs where line in (select line from answer_context where task=old.id);
    end;
    create trigger if not exists answer_task_edit before update of owner,due,state,text,kind on items begin
      delete from live_jobs where line in (select line from answer_context where task=old.id);
    end;
    create trigger if not exists answer_card_delete before delete on signal_cards begin
      delete from live_jobs where line in (select line from answer_context where card=old.id);
    end;
    create trigger if not exists answer_card_edit before update of hidden,target,value,kind on signal_cards begin
      delete from live_jobs where line in (select line from answer_context where card=old.id);
    end;
    create trigger if not exists answer_card_new after insert on signal_cards when new.kind in ('任务进度','任务调整','已调整任务') begin
      delete from live_jobs where line in (select line from answer_context where task=new.target);
    end;
    """)
    with c:
        if not c.execute('select 1 from search_schema where revision=3').fetchone():
            c.execute("insert into reply_search(reply_search) values('rebuild')")
            c.execute('insert into search_schema values(3)')

def dates(text):
    return {re.sub('^本周','周',s) for s in DATES.findall(text)}

def entry(answer,source,ref=None,note=None,mode='原话',task=None,card=None,other=None):
    return dict(answer=answer,source=source,ref=ref,note=note,mode=mode,task=task,card=card,other=other)

def topics(text):
    # Only strip a short, punctuated form of address when the following words identify a topic.
    text=text[:480].casefold()
    parts=re.split('[,，：:]',text,1)
    if len(parts)==2 and len(parts[0])<=4 and len(QUESTION.sub('',parts[1]).strip('。？?'))>=3:text=parts[1]
    words=re.findall(r'[\u4e00-\u9fffa-z0-9]{2,}',QUESTION.sub(' ',text))
    return list(dict.fromkeys(t for t in words if t not in SHORT and not t.isdecimal()))[:6]

def task_hint(c,row,topic,recall):
    q=row['text']
    progress=bool(re.search('进度|进展|完成了多少|完成百分之|百分之几|完成几成',q))
    if not progress and not re.search('负责|谁|何时|截止|什么时候|哪天|几号|期限',q):return
    task=followup.match(c,row['m'],row['id'],'',topic,recall,True)
    if not task:return
    mid=row['m']
    events=c.execute("""select s.id,s.kind,s.value,s.line,s.mid from signal_cards s
        join lines l on l.id=s.line join meetings m on m.id=l.m
        join meetings cur on cur.id=? where s.target=? and s.hidden=0
        and s.kind in ('任务进度','任务调整','已调整任务')
        and ((l.m=? and l.id<?) or (? and m.rowid<cur.rowid and m.status='已整理'))
        order by m.rowid desc,l.start desc,s.id desc""",(mid,task['id'],mid,row['id'],recall)).fetchall()
    def result(text,ev=None,mode='工作台'):
        return entry(text,'任务轨迹 · '+task['state'],ev['line'] if ev else task['line'],
                     mode=mode,task=task['id'],card=ev['id'] if ev else None,
                     other=task['line'] if ev else None)
    if progress:
        ev=next((x for x in events if x['kind']=='任务进度'),None)
        if ev:return result('最近一次提到的进度为 '+ev['value']+'。完成状态需要单独确认。',ev,'进度依据')
        return result('已找到任务，尚无可核对的进度记录。',mode='待核对')
    ev=next((x for x in events if x['kind']!='任务进度'),None)
    if ev and ev['kind']=='任务调整':return result('有人提出调整负责人或期限，请先核对交接。',ev,'待核对')
    text='负责人为'+(task['owner'] or '待确认')+'，截止时间为'+(task['due'] or '待确认')+'。'
    return result(text,ev,'工作台' if task['state']=='已确认' else '待核对')

def recall_rows(c,row,words,recall):
    # Search across the full history, while excluding subsequent meetings and future turns.
    focus=max(words,key=len)
    if len(focus)>=3:
        sql="""select l.*,m.title,m.rowid as seq from reply_search
           join lines l on l.id=reply_search.rowid join meetings m on m.id=l.m
           where reply_search match ? and ((l.m=? and l.id<?) or
             (? and l.m!=? and l.id<? and m.status='已整理'))
           order by (l.m=?) desc,m.rowid desc,l.start desc,l.id desc limit 72"""
        expr='"'+focus+'"'
        return c.execute(sql,(expr,row['m'],row['id'],recall,row['m'],row['id'],row['m']))
    # Trigram search doesn't handle short subjects. Keep them local, with exact word matching.
    return c.execute("""select l.*,'' title from lines l where m=? and id<? order by id desc limit 80""",(row['m'],row['id']))

def lookup(c,row,cfg):
    words=topics(row['text'])
    none=entry(EMPTY,'未找到相关原话',mode='待核对')
    if not words:return none
    focus=max(words,key=len)
    if len(focus)>72 or (len(words)>1 and re.search('以及|和|分别|还是|还有|或者',row['text'])):return none
    task=task_hint(c,row,focus,cfg['recall'])
    if task:return task
    hits=[]
    def consider(text,source,ref=None,note=None):
        for part in re.split(r'(?<=[。！？?!\n])',text):
            part=part.strip()
            if not part or ASK.search(part) or '这是智能助手' in part:continue
            key=part.casefold()
            if focus not in key:continue
            if any(len(t)>=2 and t not in key for t in words if t!=focus and len(t)>=3):continue
            if len(part)>190:continue
            hits.append(entry(part,source,ref,note))
    for x in recall_rows(c,row,words,cfg['recall']):
        here=x['m']==row['m']
        consider(x['text'],('本场' if here else '历史 · '+x['title'])+' · '+str(x['start']//16000)+' 秒',ref=x['id'])
    if cfg['knowledge'] and cfg['recall']:
        for doc in passages.find(c,focus,row['m'],limit=3,live=True):
            consider(doc['excerpt'],'知识库 · '+doc['title'],note=doc['id'])
    if not hits:return none
    top=hits[0]
    if UNCERTAIN.search(top['answer']):
        top.update(mode='待核对')
        return top
    first_dates=dates(top['answer'])
    for x in hits[1:]:
        other=dates(x['answer'])
        if other and first_dates and first_dates!=other:
            # Retain line evidence in addition to the note, so unsharing revokes both.
            if x['note'] and top['note']:return entry('文档中的信息不一致，请核对。','知识库',mode='冲突')
            if x['ref'] and x['ref']==top['ref']:
                return entry('同一段发言有多个时间或进度，请核对原话。',top['source'],top['ref'],mode='冲突')
            if x['note']:top,x=x,top
            return entry('发现不同的日期、时间或进度，请对照两条依据后再回答。',top['source'],top['ref'],top['note'],'冲突',other=x['ref'])
    return top

def present(c,jobs):
    for j in jobs:
        extra=c.execute("""select a.mode,a.ms,a.task,a.other,l.m as second_mid,l.text as second_text,
            m.title as second_title from answer_context a left join lines l on l.id=a.other
            left join meetings m on m.id=l.m where a.line=?""",(j['line'],)).fetchone()
        if extra:
            j.update(dict(extra))
            if j['mode']=='冲突':
                if j['ref']:
                    evidence=c.execute("select substr(text,1,240) from lines where id=?",(j['ref'],)).fetchone()
                    if evidence:j['first_text']=evidence[0]
                elif j['note']:
                    focus=max(topics(j['text']),key=len,default='')
                    if focus:
                        note=c.execute("""select substr(body,max(1,instr(lower(body),?)-24),180)
                           from notes where id=?""",(focus,j['note'])).fetchone()
                        if note:j['first_text']=note[0]
    return jobs
