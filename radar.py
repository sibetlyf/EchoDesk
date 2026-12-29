"""Synchronous, offline evidence routing. No network or model calls in the transcript write path."""
from datetime import datetime,timedelta
import re
from analysis_engine import terms
import engine,passages,followup
from difflib import SequenceMatcher
NUM='零一二三四五六七八九'
EVENT=re.compile('开会|例会|评审|复盘|周会|晨会|会议|约个会|评估会|对齐会|同步会|碰头|讨论会|开个会|培训|面试|演示会|站会')
UNCERTAIN=re.compile('或许|如果|是否|要不|可能|考虑|待定|有空|打算|建议|暂定|不确定|能否|能不能|吗|[?？]|改到|改为|改期|推迟|提前|延期|取消|不再|不要|不开|不举行|不安排|或者|还是|另定|待确认')
PROGRESS=re.compile(r'(?<!\d)(100|[1-9]?\d)\s*[%％]|百分之([零一二三四五六七八九十百两]{1,4})|已经完成|已完成|已提交|已交付|已验收|做完了|尚未完成|还没完成|未完成|阻塞|受阻|已延期')
TIME=re.compile(r'(上午|下午|早晨|早上|中午|晚上|晚间|凌晨)?\s*(\d{1,2}|[一二三四五六七八九十两零]{1,3})\s*(?:[:：](\d\d)|[点时](半|一刻|三刻|[零一二三四五六七八九十两\d]{1,3}分?)?)')
DATE=re.compile(r'今天|明天|后天|大后天|(?:下下|本|这|下)?(?:周|星期)[一二三四五六日天]|(?:\d{4}[-年/])?\d{1,2}[-月/]\d{1,2}[日号]?')
def number(s):
    s=s.replace('两','二')
    if s.isdecimal():return int(s)
    if s=='一百':return 100
    if '十' in s:
        left,right=s.split('十',1)
        return (NUM.index(left) if left else 1)*10+(NUM.index(right) if right else 0)
    return int(''.join(str(NUM.index(x)) for x in s))

def when(phrase,now):
    dates=list(DATE.finditer(phrase))
    clocks=list(TIME.finditer(phrase))
    if len(dates)!=1 or len(clocks)!=1:return None
    day=dates[0][0];clock=clocks[0]
    try:
        if day.endswith('天') and '周' not in day and '星期' not in day:
            base=now+timedelta(days=['今天','明天','后天','大后天'].index(day))
        elif '周' in day or '星期' in day:
            diff='一二三四五六日'.index(day[-1].replace('天','日'))-now.weekday()
            if day.startswith('下'):diff+=14 if day.startswith('下下') else 7
            elif diff<0 and not day.startswith(('本','这')):diff+=7
            base=now+timedelta(days=diff)
        else:
            digits=list(map(int,re.findall(r'\d+',day)))
            base=now.replace(year=digits[0] if len(digits)==3 else now.year,month=digits[-2],day=digits[-1])
        period,h,m,cn=clock.groups();hour=number(h)
        minute={'半':30,'一刻':15,'三刻':45}.get(cn)
        if minute is None:minute=number((m or cn or '0').rstrip('分'))
        if period in ('下午','晚上','晚间','中午') and hour<12:hour+=12
        if not period and 1<=hour<=6:return None
        start=base.replace(hour=hour,minute=minute,second=0,microsecond=0)
        if start>now:return start.isoformat(timespec='seconds')
    except (ValueError,IndexError,OverflowError):pass
    return None

def schema(c):
    c.executescript("""
    create table if not exists signal_cards(
        id integer primary key, mid text references meetings on delete cascade,
        line integer references lines on delete cascade, kind text, label text, value text,
        note integer references notes on delete cascade, target integer references items on delete set null,
        event integer references calendar on delete set null, hidden integer default 0,
        unique(line,kind,label));
    create index if not exists signals_by_meeting on signal_cards(mid,id);
    create index if not exists signals_by_task on signal_cards(target,id);
    create table if not exists event_alerts(
        event integer primary key references calendar on delete cascade, due text not null);
    create table if not exists event_origin(event integer primary key references calendar on delete cascade,
        mid text references meetings on delete cascade, line integer references lines on delete set null);
    create table if not exists schedule_change(
        card integer primary key references signal_cards on delete cascade,
        event integer references calendar on delete cascade,
        original_title text not null,original_due text not null,operation text not null);
    create index if not exists schedule_event on schedule_change(event);
    create trigger if not exists hide_removed_changes before delete on calendar begin
        update signal_cards set hidden=1 where id in (select card from schedule_change where event=old.id);
    end;
    create trigger if not exists suppress_old_changes after update of state,due,title on calendar
        when new.state!=old.state or new.due!=old.due or new.title!=old.title begin
        update signal_cards set hidden=1 where id in (select card from schedule_change where event=new.id);
    end;
    create trigger if not exists drop_auto_event before delete on meetings begin
        delete from calendar where id in(select event from event_origin where mid=old.id) and state in ('会议提及','已取消');
    end;
    """)
def progress(text):
    if re.search('预计|计划|希望|争取|要求|目标|如果|需要|是否|[？?]|不能|没有完成|吗|尚未达到|还没达到|没到|不到|未达到|不超过|至少|最多|大约|约为',text):return ''
    matches=list(PROGRESS.finditer(text))
    if not matches:return ''
    percents=[m for m in matches if m[1] or m[2]]
    # "已完成了百分之七十" is partial, and two percentages may belong to
    # different tasks. Never turn an invalid percentage into a completion.
    if re.search(r'[%％]|百分之',text):
        if len(percents)!=1 or re.search(r'\d[.．]\d|百分之[^，。]*点|未完成|还没完成',text):return ''
        m=percents[0]
    else:m=matches[0]
    if m[1] or m[2]:
        if not re.search('完成|进度|进展|推进|已做|达到',text):return ''
        try:n=number(m[1] or m[2])
        except ValueError:return ''
        return str(n)+'%' if 0<=n<=100 else ''
    return m[0]

def topic(text):
    return terms(re.sub('我负责|跟进|负责|完成|进度|已经|交付|提交|安排|任务|还没|进展|整理|周[一二三四五六日]|上次|我们|目前|百分之|现在|报告一下',' ',text))

CHANGE=re.compile(r'取消|不开了|不用开|改到|改为|改成|改期|推迟|提前到|移到|改在|顺延|延期')
def agenda_change(c,mid,line,phrase,now):
    """Suggest changes only to existing local mentions. Never touch auto-join bookings."""
    edit=CHANGE.search(phrase)
    if not edit:return False
    if not EVENT.search(phrase) and not re.search(r'刚才那场|刚才的会|刚才那个会|这场会|那场会',phrase):return False
    if re.search(r'不取消|别取消|不要取消|不再取消|不会取消|不改期|不改到|不推迟|不延期|照常|保持原定',phrase):return True
    candidates=[]
    for row in c.execute("""select e.* from calendar e join event_origin o on o.event=e.id
            where o.mid=? and e.state='会议提及' and e.due>? and e.url='' and e.auto=0
            order by e.id desc limit 100""",(mid,now.isoformat(timespec='seconds'))):
        title=row['title'].strip('。！ ，')
        if len(title)>=2 and title in phrase:score=100+len(title)
        else:score=len(terms(title)&terms(phrase))
        if score or re.search('刚才|这场|那场',phrase):candidates.append((score,row))
    candidates.sort(key=lambda t:-t[0])
    unique=candidates and (len(candidates)==1 or candidates[0][0]>candidates[1][0])
    if not unique:
        c.execute("insert or ignore into signal_cards(mid,line,kind,label,value) values(?,?,'变更待核对',?,'未找到唯一的原日程')",(mid,line,phrase[:150]))
        return True
    event=candidates[0][1]
    cancelled=edit[0] in ('取消','不开了','不用开')
    target=''
    if not cancelled:
        fragment=phrase[edit.end():]
        if not DATE.search(fragment) and TIME.search(fragment):
            fragment=event['due'][:10]+' '+fragment
        target=when(fragment,now) or ''
    kind='取消建议' if cancelled else '改期建议'
    change=c.execute("insert or ignore into signal_cards(mid,line,kind,label,value) values(?,?,?,?,?)",(mid,line,kind,event['title'],target))
    if change.rowcount:
        c.execute("insert into schedule_change values(?,?,?,?,?)",(change.lastrowid,event['id'],event['title'],event['due'],'cancel' if cancelled else 'move'))
    return True

def approve_change(c,key,due):
    row=c.execute("""select p.* from schedule_change p join calendar e on e.id=p.event
       join signal_cards s on s.id=p.card and s.hidden=0
       where p.card=? and e.due=p.original_due and e.title=p.original_title
       and e.state='会议提及' and e.auto=0 and e.url=''""",(key,)).fetchone()
    if not row:raise ValueError('原日程已变化，请重新查看')
    if row['operation']=='cancel':
        c.execute("update calendar set state='已取消' where id=?",(row['event'],))
    else:
        try:date=datetime.fromisoformat(due)
        except (ValueError,TypeError):raise ValueError('请选择日期和时间')
        if date.tzinfo or date<=datetime.now():raise ValueError('请选择将来的本机时间')
        stamp=date.isoformat(timespec='seconds')
        if stamp==row['original_due']:raise ValueError('请选择不同的时间')
        if c.execute("""select 1 from calendar where id!=? and state in ('已计划','会议提及')
            and abs(strftime('%s',due)-strftime('%s',?))<1800 limit 1""",(row['event'],stamp)).fetchone():
            raise ValueError('前后半小时内已有日程，原时间已保留')
        c.execute('update calendar set due=? where id=?',(stamp,row['event']))
        c.execute("update signal_cards set value=? where event=? and kind='日程'",(stamp,row['event']))
    c.execute("insert into ops(mid,kind,summary) select mid,'日程变更',? from signal_cards where id=?",
              (row['original_title']+' · '+row['original_due']+' → '+('已取消' if row['operation']=='cancel' else stamp),key))

def confirm_tasks(c,cfg,mid,line,speaker,text):
    count=0
    # Only confirm explicit, attributable first-person commitments from this line.
    if (cfg.get('autoTasks') and speaker and not speaker.startswith(('未识别','发言人','说话人'))
        and not UNCERTAIN.search(text) and not re.search('；|;|但是|除非|假如|不|没|别|转交|代为|他说|她说|撤回|取消|假设|引述|引用|[“”"]',text)
        and re.match(r'^\s*(?:(?:今天|明天|后天|本周|下周|周[一二三四五六日])[,， ]*)?我(?:来负责|负责|承诺)',text)):
        for task in c.execute("""select * from items where line=? and kind='待办' and state='待核对'
                and owner=? and length(text) between 6 and 150 and id not in (select * from human_items)""",(line,speaker)):
            if not c.execute("select 1 from items where id<>? and text=? and state!='已忽略'",(task['id'],task['text'])).fetchone():
                c.execute("update items set state='已确认' where id=?",(task['id'],))
                c.execute("""insert or ignore into signal_cards(mid,line,kind,label,value,target)
                    values(?,?,'自动确认',?,'本人明确承诺 · 可撤销',?)""",(mid,line,task['text'],task['id']))
                count+=1
    return count


def route(c,mid,line,speaker,text,allow_event=False,now=None,cfg=None):
    cfg=cfg or engine.settings(c)
    if not cfg.get('agent') or c.execute('select 1 from agent_pauses where mid=?',(mid,)).fetchone():return
    now=now or datetime.now()
    allow_event=allow_event and not cfg['suggestOnly']
    def card(kind,label,value,**links):
        if kind in ('日程','资料') and c.execute("select 1 from signal_cards where mid=? and kind=? and label=? and value=? and hidden=0",(mid,kind,label[:150],value[:250])).fetchone():return
        c.execute("""insert or ignore into signal_cards(mid,line,kind,label,value,note,target,event)
            values(?,?,?,?,?,?,?,?)""",(mid,line,kind,label[:150],value[:250],links.get('note'),links.get('target'),links.get('event')))
    if cfg['knowledge'] and cfg['recall'] and re.search(r'上次|之前|文档|资料|方案|文件|表格|附件|清单|报告|纪要|《|PPT|Excel|Word',text,re.I):
        for match in passages.find(c,text,mid,2,live=True):
            card('资料',match['title'],match['excerpt'] or '打开原文',note=match['id'])
    if allow_event:confirm_tasks(c,cfg,mid,line,speaker,text)
    for phrase in re.split('[。；;！\n]',text):
        if not phrase:continue
        changed=agenda_change(c,mid,line,phrase,now)
        if not changed and EVENT.search(phrase) and (DATE.search(phrase) or TIME.search(phrase) or '改期' in phrase):
            due=when(phrase,now)
            title=re.sub(r'^(那就|我们|确定|定在|安排|定于|在|请大家|召开|举行|开(?=.{2,}会)|，|、|,|\s)+','',TIME.sub('',DATE.sub('',phrase))).strip(' ，,')
            if '提醒我' in phrase:
                from reminders import parse
                reminders = parse(phrase)
                if len(reminders)==1 and '（会议号 ' in reminders[0][0]:
                    title=reminders[0][0]
            title=(title or '会议安排')[:54]
            previous=c.execute("""select e.* from event_origin o join calendar e on o.event=e.id
              where o.mid=? and (o.line=? or e.due=?) order by e.id desc limit 1""",(mid,line,due)).fetchone()
            if previous and previous['state']=='已取消' and previous['title']==title:continue
            conflict=c.execute("select id from calendar where state in ('已计划','会议提及') and abs(strftime('%s',due)-strftime('%s',?))<1800 limit 1",(due,)).fetchone() if due else None
            if previous and previous['due']==due and previous['title']==title and previous['state']=='会议提及' and not UNCERTAIN.search(phrase):
                card('日程',previous['title'],due,event=previous['id']);continue
            if not due or NO_EVENT.search(phrase) or UNCERTAIN.search(phrase) or not cfg['agendaCapture'] or not allow_event:
                card('日程建议',title if '（会议号 ' in title else phrase,due or '');continue
            if previous or conflict:
                card('日程冲突',title if '（会议号 ' in title else phrase,due);continue
            event=c.execute("insert into calendar(title,due,url,state,auto,mid) values(?,?,'','会议提及',0,?)",(title,due,mid)).lastrowid
            c.execute('insert into event_origin values(?,?,?)',(event,mid,line))
            card('日程',title,due,event=event)
        if not changed and not EVENT.search(phrase):
            followup.propose(c,mid,line,speaker,phrase,cfg['recall'])
        value=progress(phrase)
        if not value:continue
        hit=followup.match(c,mid,line,speaker,phrase,cfg['recall']) if cfg['autoProgress'] and not cfg['suggestOnly'] else None
        # A pause often separates the topic and percentage into adjacent ASR rows.
        # Infer only the explicit, named-speaker continuation with no new topic.
        if (not hit and cfg['autoProgress'] and not cfg['suggestOnly'] and speaker
            and not re.match('未识别|发言人|对方|未知',speaker)
            and re.fullmatch(r'(?:这项任务|这个任务|这项|这个)?(?:目前|现在)?(?:进度(?:为|到|达到)?|已经完成|已完成)(?:了)?(?:百分之[零一二三四五六七八九十百两]+|\d+[%％])[。，！ ]*',text.strip())):
            prev=c.execute('''select p.text,p.speaker,p.track,s.track,p.stop,s.start from lines p join lines s on p.m=s.m
                where s.id=? and p.start<s.start order by p.start desc,p.id desc limit 1''',(line,)).fetchone()
            if (prev and prev[1]==speaker and prev[2]==prev[3] and 0<=prev[5]-prev[4]<=16000*4
                and len(prev[0])<=50 and not re.search(r'取消|不是|和|以及|另|[、？?%％]|百分之|如果|预计|计划|可能',prev[0])):
                hit=followup.match(c,mid,line,speaker,prev[0],cfg['recall'])
        card('任务进度' if hit else '进度待关联',hit['text'] if hit else phrase,value,target=hit['id'] if hit else None)

def cards(c,mid,key=None):
    cfg=engine.settings(c)
    return [dict(x) for x in c.execute("""select s.*,l.text,l.start,p.original_due,p.operation,
        t.old_text,t.old_owner,t.old_due,t.new_owner,t.new_due,t.applied from signal_cards s join lines l on l.id=s.line left join schedule_change p on p.card=s.id
        left join task_changes t on t.card=s.id left join calendar e on e.id=s.event left join library b on b.nid=s.note
        where (?='' or s.mid=?) and (? is null or s.id=?) and s.hidden=0 and (s.kind!='资料' or (? and b.nid is not null))
        and (s.kind!='日程' or e.state='会议提及') order by (select rowid from meetings where id=s.mid) desc,l.start desc,l.id desc,s.id desc limit 40""",(mid,mid,key,key,cfg['knowledge'] and cfg['recall']))]

def next_wakeup(c):
    if not c.execute("select 1 from calendar where state='会议提及' limit 1").fetchone():
        return c.execute("select min(due) from calendar where state='已计划'").fetchone()[0]
    return c.execute("""select min(due) from calendar e where state='已计划' or
        (state='会议提及' and exists(select 1 from event_origin o where o.event=e.id)
        and not exists(select 1 from event_alerts a where a.event=e.id and a.due=e.due))""").fetchone()[0]


def remind(db, notify, now):
    with db() as c:
        if not c.execute("select 1 from calendar where state='会议提及' and due<=? limit 1",
                         (now.isoformat(timespec='seconds'),)).fetchone():
            return
        event=c.execute("""select e.* from calendar e join event_origin o on o.event=e.id
            where e.state='会议提及' and e.due<=? and not exists
            (select 1 from event_alerts a where a.event=e.id and a.due=e.due)
            order by e.due desc limit 1""",(now.isoformat(timespec='seconds'),)).fetchone()
        if not event:
            return
        if event['due'] >= (now-timedelta(minutes=10)).isoformat(timespec='seconds'):
            notify('日程提醒 · '+event['due'][11:16]+' '+event['title'])
        c.execute('insert or replace into event_alerts values(?,?)',(event['id'],event['due']))


NO_EVENT=re.compile('不用|无需|别提醒|举例|假设|比如|假如|不参加|并非|不要|不必|不去|已结束|不需要')

def model_event(c,mid,item,cfg,base,now):
    """Validate the original appointment separately. Never execute a URL."""
    if cfg['suggestOnly'] or not cfg['agendaCapture'] or not cfg['agent']:
        return
    key=item['refs'][0]
    row=c.execute('select text from lines where id=? and m=?',(key,mid)).fetchone()
    if not row or not EVENT.search(row[0]) or UNCERTAIN.search(row[0]) or NO_EVENT.search(row[0]):
        return
    phrase=row[0]
    stamp=when(phrase,base)
    if not stamp or stamp!=when(item['due'],base) or stamp<=now.isoformat(timespec='seconds'):
        return
    if c.execute("""select 1 from event_origin where mid=? and line=?
        union all select 1 from signal_cards where mid=? and line=? and hidden=1 and kind like '日程%'
        union all select 1 from calendar where state in ('已计划','会议提及','已取消')
        and abs(strftime('%s',due)-strftime('%s',?))<1800""",(mid,key,mid,key,stamp)).fetchone():
        return
    for later, in c.execute("select text from lines where m=? and id>? order by start,id",(mid,key)):
        if re.search('取消|改期|改到|延期',later):
            day=DATE.search(later) or re.search('下周|下个月|下月',later)
            if day and day[0]!=DATE.search(phrase)[0] and not re.search('改到|延期|改期',later):
                continue
            return
    title=item['title']
    if any(n not in phrase for n in re.findall(r'\d+',title)):
        return
    event=c.execute("""insert into calendar(title,due,url,state,auto,mid)
        values(?,?,'','会议提及',0,?)""",(title,stamp,mid)).lastrowid
    c.execute('insert into event_origin values(?,?,?)',(event,mid,key))
    c.execute("delete from signal_cards where mid=? and line=? and kind='日程建议' and hidden=0",(mid,key))
    c.execute("insert or ignore into signal_cards(mid,line,kind,label,value,event) values(?,?,'日程',?,?,?)",
              (mid,key,title,stamp,event))
