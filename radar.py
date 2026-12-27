"""Synchronous, offline evidence routing. No network or model calls in the transcript write path."""
from datetime import datetime,timedelta
import re
from analysis_engine import terms
import engine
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
    create table if not exists event_origin(event integer primary key references calendar on delete cascade,
        mid text references meetings on delete cascade, line integer references lines on delete set null);
    create trigger if not exists drop_auto_event before delete on meetings begin
        delete from calendar where id in(select event from event_origin where mid=old.id) and state in ('会议提及','已取消');
    end;
    """)
def progress(text):
    if re.search('预计|计划|希望|争取|要求|目标|如果|需要|是否|[？?]|不能|没有完成|吗|尚未达到',text):return ''
    m=PROGRESS.search(text)
    if not m:return ''
    if m[1] or m[2]:
        if not re.search('完成|进度|进展|推进|已做|达到',text):return ''
        try:n=number(m[1] or m[2])
        except ValueError:return ''
        return str(n)+'%' if 0<=n<=100 else ''
    return m[0]

def topic(text):
    return terms(re.sub('我负责|跟进|负责|完成|进度|已经|交付|提交|安排|任务|还没|进展|整理|周[一二三四五六日]|上次|我们|目前|百分之|现在|报告一下',' ',text))

def route(c,mid,line,speaker,text,allow_event=False,now=None):
    cfg=engine.settings(c)
    if not cfg.get('agent') or c.execute('select 1 from agent_pauses where mid=?',(mid,)).fetchone():return
    now=now or datetime.now()
    def card(kind,label,value,**links):
        if kind in ('日程','资料') and c.execute("select 1 from signal_cards where mid=? and kind=? and label=? and value=? and hidden=0",(mid,kind,label[:150],value[:250])).fetchone():return
        c.execute("""insert or ignore into signal_cards(mid,line,kind,label,value,note,target,event)
            values(?,?,?,?,?,?,?,?)""",(mid,line,kind,label[:150],value[:250],links.get('note'),links.get('target'),links.get('event')))
    if cfg['knowledge'] and cfg['recall'] and re.search(r'上次|之前|文档|资料|方案|文件|表格|附件|清单|报告|纪要|《|PPT|Excel|Word',text,re.I):
        matches=[]
        tokens=terms(text)
        for n in c.execute("select n.title,n.id from library l join notes n on l.nid=n.id where n.meeting is null or n.meeting!=? order by n.updated desc limit 1500",(mid,)):
            title=n['title'];norm=re.sub(r'\.\w+$','',title).strip('《》 ')
            overlap=len(terms(norm)&tokens)
            if len(norm)>=3 and (norm.lower() in text.lower() or overlap>=max(3,len(terms(norm))*.66)):
                matches.append((overlap,n['id'],title))
        for score,nid,title in sorted(matches,reverse=True)[:2]:card('资料',title,'已共享 · 打开原文',note=nid)
    for phrase in re.split('[。；;！\n]',text):
        if not phrase:continue
        if EVENT.search(phrase) and (DATE.search(phrase) or TIME.search(phrase) or '改期' in phrase):
            due=when(phrase,now)
            title=re.sub(r'^(那就|我们|确定|定在|安排|定于|在|请大家|召开|举行|开(?=.{2,}会)|，|、|,|\s)+','',TIME.sub('',DATE.sub('',phrase))).strip(' ，,')
            title=(title or '会议安排')[:54]
            previous=c.execute("""select e.* from event_origin o join calendar e on o.event=e.id
              where o.mid=? and (o.line=? or e.due=?) order by e.id desc limit 1""",(mid,line,due)).fetchone()
            if previous and previous['state']=='已取消' and previous['title']==title:continue
            conflict=c.execute("select id from calendar where state in ('已计划','会议提及') and abs(strftime('%s',due)-strftime('%s',?))<1800 limit 1",(due,)).fetchone() if due else None
            if previous and previous['due']==due and previous['title']==title and previous['state']=='会议提及' and not UNCERTAIN.search(phrase):
                card('日程',previous['title'],due,event=previous['id']);continue
            if not due or UNCERTAIN.search(phrase) or not cfg['agendaCapture'] or not allow_event:
                card('日程建议',phrase,due or '');continue
            if previous or conflict:
                card('日程冲突',phrase,due);continue
            event=c.execute("insert into calendar(title,due,url,state,auto,mid) values(?,?,'','会议提及',0,?)",(title,due,mid)).lastrowid
            c.execute('insert into event_origin values(?,?,?)',(event,mid,line))
            card('日程',title,due,event=event)
        value=progress(phrase)
        if not value:continue
        matches=[]
        tokens=topic(phrase)
        for item in c.execute("""select i.id,i.text,i.owner,l.m from items i join lines l on l.id=i.line
            where i.kind='待办' and i.state in ('已确认','待核对') and l.id!=? and (l.m=? or ?)
            order by i.id desc limit 400""",(line,mid,cfg['recall'])):
            score=len(topic(item['text'])&tokens)
            if score>=2 and (not item['owner'] or not speaker or item['owner']==speaker or item['owner'] in phrase):
                matches.append((score+(item['m']==mid),item['id'],item['text']))
        matches.sort(reverse=True)
        hit=matches[0] if matches and (len(matches)==1 or matches[0][0]>matches[1][0]) else None
        card('任务进度' if hit else '进度待关联',hit[2] if hit else phrase,value,target=hit[1] if hit else None)

def cards(c,mid):
    return [dict(x) for x in c.execute("""select s.*,l.text,l.start from signal_cards s join lines l on l.id=s.line
        left join calendar e on e.id=s.event left join library b on b.nid=s.note
        where (?='' or s.mid=?) and s.hidden=0 and (s.kind!='资料' or b.nid is not null)
        and (s.kind!='日程' or e.state='会议提及') order by s.id desc limit 40""",(mid,mid))]
