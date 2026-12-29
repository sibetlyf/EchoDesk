"""Meeting tools return revocable references. No arbitrary code or remote actions."""
import hashlib
import json
import math
import re
import passages
from analysis_engine import terms

TOOLS = {}


def tool(name, label, *permissions):
    def register(fn):
        if name in TOOLS:
            raise ValueError("duplicate tool")
        TOOLS[name] = (label, permissions, fn)
        return fn
    return register


def allowed(cfg):
    return {name: label for name,(label,needs,_) in TOOLS.items() if all(cfg[k] for k in needs)}


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


# Python port of matchScore, DeepSeek Harness a27af8b, MIT, copyright 2026 DeepSeek.
# packages/session-search/session-search-sqlite/src/match.ts. See DeepSeek-Harness-LICENSE.txt.
def match_score(hits, words, run, query, span, whole, length):
    occurrences = 1 + math.log(hits)
    phrase = run / query
    near = min(1, query / span)
    cohesion = 1 + 2 * phrase * phrase + .5 * near
    exactness = (2 if whole else 1) * (1 + 1.5 * sum(words) / len(words))
    return occurrences * exactness * cohesion / (1 + math.log1p(length / 1000) * (1 - .5 * phrase))


def rank(query, text):
    """Use overlapping Chinese bigrams and individual English words for candidate matching."""
    text,query = text.casefold()[:900],query.casefold()[:800]
    common = terms(query) & terms(text)
    if len(common)<2 and not any(len(t)>=4 and not t.isdecimal() for t in common):
        return 0
    tokens = sorted(common,key=query.index)[:32]
    positions = [text.index(t) for t in tokens]
    run = best = 1
    for i in range(1,len(tokens)):
        delta = positions[i]-positions[i-1]
        run = run+1 if 0<delta<=len(tokens[i-1])+1 else 1
        best = max(best,run)
    length = sum(map(len,tokens))
    words = [bool(re.search(r'(?<!\w)'+re.escape(t)+r'(?!\w)',text)) for t in tokens]
    return len(tokens)*match_score(sum(text.count(t) for t in tokens),words,best,len(tokens),
                                   max(positions)-min(positions)+1,all(words),len(text))


def line_ref(r, text=None):
    return dict(mid=r['m'],line=r['line'],text=(text or r['text'])[:350])


@tool('transcript','本场原话')
def transcript(c,mid,q):
    rows=c.execute("select m,id as line,speaker,text from lines where m=? order by start desc,id desc limit 300",(mid,))
    return [line_ref(r,r['speaker']+' · '+r['text']) for r in
            sorted(rows,key=lambda x:-rank(q,x['text']))[:4]]


@tool('reading','可读稿对照')
def reading(c,mid,q):
    import readable
    revised={r['id']:r['text'] for r in readable.read(c,mid)}
    if not revised:return []
    rows=c.execute('select m,id as line,text from lines where m=? order by start',(mid,))
    candidates=[r for r in rows if r['line'] in revised]
    def score(r):
        return rank(q,revised[r['line']])
    return [line_ref(r,'原话 '+r['text'][:145]+' ／ 可读稿 '+revised[r['line']][:145])
            for r in sorted(candidates,key=score,reverse=True)[:4]]


@tool('actions','任务与决议')
def actions(c,mid,q):
    rows=c.execute("""select i.*,l.m from items i join lines l on i.line=l.id where l.m=?
           and i.state!='已忽略' order by i.id desc limit 100""",(mid,))
    return [line_ref(r,' · '.join(filter(None,[r['kind'],r['state'],r['text'],r['owner'],r['due']])))
            for r in sorted(rows,key=lambda x:-rank(q,x['text']))[:6]]


@tool('calendar','日程与冲突')
def calendar(c,mid,q):
    return [line_ref(r) for r in c.execute("""select mid as m,line,kind||' · '||label||' '||value as text
            from signal_cards where mid=? and hidden=0 and (kind like '日程%' or kind like '%改期%')
            order by id desc limit 5""",(mid,))]


@tool('knowledge','共享文档','knowledge','recall')
def knowledge(c,mid,q):
    return [dict(note=r['id'],version=r['version'],text=r['title']+' · '+r['excerpt'])
            for r in passages.find(c,q,mid,3,live=True)]


@tool('memory','长期记忆','recall')
def memory(c,mid,q):
    # Pinned originals and confirmed facts are joined live. Edits/deletion invalidate the source.
    rows=c.execute("""select l.id as line,l.m,l.text,m.title,p.line as pinned from lines l
        join meetings m on l.m=m.id left join agent_pins p on p.line=l.id
        where l.m!=? and m.status='已整理' and m.rowid<(select rowid from meetings where id=?)
        and (p.line is not null or l.id in (select line from items where state='已确认'))
        order by pinned is not null desc,l.id desc limit 800""",(mid,mid))
    scored=[]
    for r in rows:
        score=rank(q,r['title']+' '+r['text'])
        if score:
            scored.append((score*(1.4 if r['pinned'] else 1),line_ref(r,r['title']+' · '+r['text'])))
    return [ref for _,ref in sorted(scored,key=lambda p:-p[0])[:4]]


@tool('history','历史发言','recall')
def history(c,mid,q):
    import minutes
    lines=c.execute('select * from lines where m=? order by start,id',(mid,)).fetchall()
    result=[]
    for r in minutes.recall(c,mid,lines)[:4]:
        origin=c.execute("select m,id as line,text from lines where id=?",(r['id'],)).fetchone()
        if origin:result.append(line_ref(origin,r['title']+' · '+origin['text']))
    return result


@tool('progress','进度与交接')
def progress(c,mid,q):
    return [line_ref(r) for r in c.execute("""select mid as m,line,kind||' · '||label||' '||value as text
        from signal_cards where mid=? and hidden=0 and (kind like '%进度%' or kind like '%任务%')
        order by id desc limit 5""",(mid,))]


@tool('review','未决与缺项')
def review(c,mid,q):
    rows=c.execute("""select l.m,i.* from items i join lines l on i.line=l.id where l.m=?
        and state not in ('已忽略','已完成') and (i.kind='风险与未决' or
        (i.kind='待办' and (owner='' or due=''))) order by i.id desc limit 5""",(mid,))
    return [line_ref(r,('待核对风险' if r['kind']!='待办' else '待补'+
        '、'.join(x for x,v in [('负责人',r['owner']),('期限',r['due'])] if not v))+' · '+r['text']) for r in rows]


def execute(c,mid,cfg,name,focus):
    if name not in allowed(cfg):raise ValueError('工具权限已关闭')
    return TOOLS[name][2](c,mid,focus)

@tool('speakers','发言人核对')
def speakers(c,mid,q):
    # Representative utterance per label, never expose embeddings or infer an identity.
    rows=c.execute("""select m,id as line,speaker,text,n from (
        select *,row_number() over(partition by speaker order by start desc,id desc) as rn,
        count(*) over(partition by speaker) as n from lines where m=?)
        where rn=1 order by n desc,line desc limit 12""",(mid,))
    return [line_ref(r,f"{r['speaker'] or '待确认'} · {r['n']} 段 · {r['text']}") for r in rows]


@tool('changes','跨会任务变更','recall')
def changes(c,mid,q):
    return [line_ref(r) for r in c.execute("""select s.mid as m,s.line,
        case t.applied when 1 then '已应用' else '待确认' end || ' · ' || s.label || ' · ' ||
        coalesce(t.old_owner,'') || ' → ' || coalesce(t.new_owner,'') || ' · ' ||
        coalesce(t.old_due,'') || ' → ' || coalesce(t.new_due,'') as text
        from signal_cards s join task_changes t on s.id=t.card join items i on s.target=i.id
        where s.mid=? and s.hidden=0 and i.state!='已忽略' order by s.id desc limit 5""",(mid,))]


@tool('schedule','入会安排')
def schedule(c,mid,q):
    return [line_ref(r) for r in c.execute("""select s.mid as m,s.line,
        a.title||' · '||a.due||' · '||a.state as text from signal_cards s
        join calendar a on s.event=a.id where s.mid=? and s.hidden=0 order by a.due limit 8""",(mid,))]


@tool('questions','代答与提问状态')
def questions(c,mid,q):
    return [line_ref(r) for r in c.execute("""select l.m,l.id as line,
        j.phase||' · '||l.text as text from lines l join live_jobs j on l.id=j.line
        where l.m=? order by l.start desc limit 5""",(mid,))]


@tool('open_tasks','历史未结事项','recall')
def open_tasks(c,mid,q):
    rows=c.execute("""select l.m,l.id as line,i.text,i.owner,i.due,m.title from items i
        join lines l on l.id=i.line join meetings m on m.id=l.m
        where m.status='已整理' and m.rowid<(select rowid from meetings where id=?)
        and i.kind='待办' and i.state in ('待核对','已确认') order by i.id desc limit 500""",(mid,))
    scored=[]
    for r in rows:
        score=rank(q,r['title']+' '+r['text']+' '+r['owner'])
        if score:scored.append((score,line_ref(r,' · '.join(filter(None,[r['title'],r['text'],r['owner'],r['due']])))))
    return [ref for _,ref in sorted(scored,key=lambda pair:-pair[0])[:6]]
