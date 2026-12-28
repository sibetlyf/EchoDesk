"""Task continuity across spoken updates, minutes and the local workbench."""
import re
from analysis_engine import TIME, CLOCK, terms

def setup(c):
    c.executescript("""
    create table if not exists task_changes(
      card integer primary key references signal_cards on delete cascade,
      old_text text, old_owner text, old_due text, old_state text,
      new_owner text, new_due text, applied integer not null default 0);
    create index if not exists task_by_line on items(line,kind);
    create index if not exists routed_line on signal_cards(line);
    create view if not exists open_tasks as
      select id,text from items where kind='待办' and state in ('待核对','已确认');
    create virtual table if not exists task_search using fts5(
      text,content='open_tasks',content_rowid='id',tokenize='trigram');
    create trigger if not exists task_index_add after insert on items
      when new.kind='待办' and new.state in ('待核对','已确认') begin
        insert into task_search(rowid,text) values(new.id,new.text);
    end;
    create trigger if not exists task_index_remove before delete on items
      when old.kind='待办' and old.state in ('待核对','已确认') begin
        insert into task_search(task_search,rowid,text) values('delete',old.id,old.text);
    end;
    create trigger if not exists task_index_edit after update of text,state,kind on items begin
        insert into task_search(task_search,rowid,text) select 'delete',old.id,old.text
            where old.kind='待办' and old.state in ('待核对','已确认');
        insert into task_search(rowid,text) select new.id,new.text
            where new.kind='待办' and new.state in ('待核对','已确认');
    end;
    create trigger if not exists task_candidate_gone before delete on items begin
        delete from signal_cards where target=old.id and kind in ('任务调整','已调整任务');
        update signal_cards set kind='进度待关联',label=substr((select text from lines where id=signal_cards.line),1,150)
          where target=old.id and kind='任务进度' and exists(select 1 from lines where id=signal_cards.line);
    end;
    create table if not exists task_schema(version integer primary key);
    """)
    with c:
        if not c.execute("select 1 from task_schema where version=1").fetchone():
            c.execute("insert into task_search(task_search) values('rebuild')")
            c.execute("insert into task_schema values(1)")

FILLER=re.compile(r'上次|此前|这个|那个|关于|项目|负责|我来|跟进|准备|提交|更新|交付|安排|推进|完成|进度|进展|目前|已经|尚未|任务|工作|整理|做完|转交给|交给|调整为|改为|改由|换成|接手|截止|期限|延期|改到|推迟到|延至|提前到|下周|百分之[零一二三四五六七八九十百两]+')
def subject(text):
    return FILLER.sub(' ',TIME.sub(' ',CLOCK.sub(' ',text))).casefold()

def match(c,mid,line,speaker,text,recall,change=False):
    """Rank only preceding assignments. Same subject on two tasks requires a choice."""
    topic=subject(text)
    chunks=re.findall(r'[\u4e00-\u9fffa-z0-9]{3,}',topic)
    phrases=list(dict.fromkeys(chunk[i:i+3] for chunk in chunks for i in range(len(chunk)-2)))[:48]
    if not phrases:return None
    expr=' OR '.join('"'+x+'"' for x in phrases)
    candidates=c.execute("""select i.*,l.m from task_search
       join items i on i.id=task_search.rowid join lines l on l.id=i.line
       join meetings m on m.id=l.m join lines src on src.id=? join meetings cur on cur.id=src.m
       where task_search match ? and i.kind='待办' and i.state in ('已确认','待核对')
       and ((l.m=? and (l.start<src.start or (l.start=src.start and l.id<src.id)))
          or (? and m.rowid<cur.rowid and m.status='已整理'))
       limit 257""",(line,expr,mid,recall)).fetchall()
    if len(candidates)>256:return None
    ranked=[]
    for row in candidates:
        owner=row['owner']
        if not change and owner and speaker and owner!=speaker and owner not in text:continue
        key=subject(row['text'])
        if owner:key=key.replace(owner.casefold(),' ')
        grams={w for w in phrases if w in key and not w.isdecimal()}
        if not grams:continue
        # Shared nouns alone ("测试报告") cannot identify a project when both
        # sides include different qualifiers. Prefer an intact subject phrase.
        key_chunks=re.findall(r'[\u4e00-\u9fffa-z0-9]{3,}',key)
        if not any((a in b or b in a) and not a.isdecimal() for a in chunks for b in key_chunks):continue
        common=terms(key)&terms(topic)
        score=len(grams)*3+len(common)+int(bool(owner and owner in text))
        ranked.append((score,row))
    ranked.sort(key=lambda pair:-pair[0])
    if len(ranked)>1 and ranked[0][0]-ranked[1][0]<2:return None
    return ranked[0][1] if ranked else None

HANDOFF=re.compile(r'(?:改由|换由|改交给|转交给|换成|转给|交由|负责人改为|负责人换成|改成由)\s*([\u4e00-\u9fff]{2,4}?|[A-Za-z]{2,20})(?=来?负责|跟进|接手|处理|[，,。；;！!\s]|$)|由([\u4e00-\u9fff]{2,4}?)接手')
SHIFT=re.compile(r'改到|调整到|提前到|顺延到|推迟到|延至|延期至|截止(?:日期|时间)?改为|期限改为')
NEGATIVE=re.compile(r'如果|假如|可能|建议|考虑|要不|是否|能否|不再|别改|不要|不改|不由|不转|不交|不会|暂不|[吗？?]|待定|尚未|未确定|或者|还没|不用|暂缓')
def parse(text):
    handoffs=list(HANDOFF.finditer(text))
    moves=list(SHIFT.finditer(text))
    if not handoffs and not moves:return None
    if NEGATIVE.search(text) or len(handoffs)>1 or len(moves)>1:return ()
    if handoffs and re.search(r'还是|或者|和[\u4e00-\u9fff]{2,4}负责|请问|另外|再由',text):return ()
    name=next(filter(None,handoffs[0].groups())) if handoffs else ''
    if name in ('我们','大家','同事','其他人','负责人','别人','你们','他们','我来'):return ()
    deadline=''
    if moves:
        tail=text[moves[0].end():]
        days=TIME.findall(tail)
        clocks=CLOCK.findall(tail)
        if len(days)!=1 or len(clocks)>1:return ()
        deadline=' '.join(days+clocks)
    return name,deadline

def propose(c,mid,line,speaker,text,recall):
    values=parse(text)
    if not values:return False
    owner,due=values
    row=match(c,mid,line,speaker,text,recall,True)
    details=' · '.join(x for x in [owner,due] if x)
    if row and (not owner or row['owner']==owner) and (not due or row['due']==due):return True
    key=c.execute("""insert or ignore into signal_cards(mid,line,kind,label,value,target)
        values(?,?,'任务调整',?,?,?)""",(mid,line,(row['text'] if row else text)[:150],details,row['id'] if row else None))
    if key.rowcount:
        before=[row[field] if row else None for field in ('text','owner','due','state')]
        c.execute("""insert into task_changes(card,old_text,old_owner,old_due,old_state,new_owner,new_due)
           values(?,?,?,?,?,?,?)""",(key.lastrowid,*before,owner,due))
    return True

def apply(c,card,data):
    change=c.execute("select * from task_changes where card=? and applied=0",(card['id'],)).fetchone()
    if not change or card['kind']!='任务调整':raise ValueError('该调整已经处理')
    target=card['target'] or data.get('target')
    row=c.execute("""select i.*,l.m from items i join lines l on l.id=i.line where i.id=? and i.kind='待办'
         and i.state in ('已确认','待核对')""",(target,)).fetchone()
    if not row:raise ValueError('请选择尚未完成的任务')
    if row['m']!=card['mid']:
        import engine
        if not engine.settings(c)['recall']:raise ValueError('历史召回已关闭，不修改其他会议的任务')
    fields=('text','owner','due','state')
    before=[row[k] for k in fields]
    if card['target']:
        expected=[change['old_'+k] for k in fields]
    else:
        expected=data.get('before')
    if before!=expected:raise ValueError('任务内容已更新，请重新核对，原任务已保留')
    owner=change['new_owner'] or row['owner']
    due=change['new_due'] or row['due']
    if (owner,due)==(row['owner'],row['due']):raise ValueError('原任务已是该安排')
    # The original line stays intact. Remove a superseded deadline from the
    # displayed assignment only when its simple spoken form can be parsed.
    text=row['text']
    if row['owner']!=owner or row['due']!=due:
        clean=re.sub(r'^(?:我负责|我来|我会|(?:请|由)?'+re.escape(row['owner'] or '未指定')+r'(?:来负责|负责|跟进))','',text).strip()
        if row['due']:
            deadline='\\s*'.join(re.escape(v) for v in row['due'].split())
            clean=re.sub(r'^(?:在|于)?'+deadline+r'(?:之前|前)?','',clean)
        clean=clean.strip('。 ，；')
        if len(clean)>=3 and not TIME.search(clean) and not c.execute(
            "select 1 from items where line=? and text=? and kind='待办' and id!=?",(row['line'],clean,target)).fetchone():
            text=clean
    c.execute("update items set text=?,owner=?,due=?,state='已确认' where id=?",(text,owner,due,target))
    c.execute("insert or ignore into human_items values(?)",(target,))
    c.execute("""update task_changes set old_text=?,old_owner=?,old_due=?,old_state=?,
        new_owner=?,new_due=?,applied=1 where card=?""",(*before,owner,due,card['id']))
    c.execute("""update signal_cards set kind='已调整任务',label=?,target=?,value=? where id=?""",
              (text[:150],target,' · '.join([owner or '未指定',due or '待确认']),card['id']))
    c.execute("insert into ops(mid,kind,summary) values(?,'任务调整',?)",(card['mid'],'已确认更新任务 #'+str(target)))
    return row['m']

def timeline(c,key):
    item=c.execute("""select i.*,l.m from items i join lines l on l.id=i.line
      where i.id=? and i.kind='待办'""",(key,)).fetchone()
    if not item:raise ValueError('任务已经移除')
    data=[]
    for row in c.execute("""select l.id,l.m,l.text,l.speaker,l.start,m.title,m.created,
          s.kind,s.value,s.id card,t.old_owner,t.old_due,t.applied
        from lines l join meetings m on m.id=l.m
        left join signal_cards s on s.line=l.id and s.hidden=0 and s.target=?
        left join task_changes t on t.card=s.id
        where l.id in (?,?) or l.id in (select line from signal_cards where target=? and hidden=0)
        order by m.rowid,l.start,l.id,s.id""",(key,item['line'],item['evidence'],key)):
        entry=dict(row)
        if not entry['kind']:entry['kind']='原始任务' if row['id']==item['line'] else '期限更正'
        data.append(entry)
    return dict(item=dict(item),events=data)
