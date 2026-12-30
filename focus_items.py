"""Conservative draft consolidation and bounded reading lists. Original lines stay intact."""
import re
from collections import Counter
from analysis_engine import TIME,CLOCK

LIMIT={'待办':5,'风险与未决':3,'决议':3,'关键信息':3}
RESOLVED=re.compile(r'(.{2,60}?)(?:的)?(?:问题|风险|故障|阻塞)(?:已经|已)(?:解决|消除|解除|修复|排除)[。！!]*$')
METRIC=re.compile(r'([\w]{0,26}?(?:预算|成本|库存|交付数量|目标产量|目标用户数|采购数量|用户数))(?:更新为|改为|调整为|调整到|目前为|现为|为|是|约为|[:：])(\d+(?:\.\d+)?)(万元|万|元|人|台|套|件|个|%)')
def metric(text):
    value=normalize(text)
    if re.search('预计|可能|大约|如果|建议|计划|假设|约为|争取|不|没|是否',value):return
    match=METRIC.fullmatch(value)
    if match:return match[1],match[3]
def normalize(text):
    return re.sub(r'[\s，,。！!；;：:、]+','',text.casefold())

def identity(kind,text,owner):
    value=normalize(text)
    if kind=='待办':
        value=normalize(TIME.sub('',CLOCK.sub('',value)))
        if owner:value=re.sub('^(?:请|由)?'+re.escape(owner.casefold()),'',value)
        value=re.sub('^(?:我来负责|我负责|我来|我会|我将|负责|来负责|请|务必|记得)','',value)
        value=re.sub('^(?:在|于)?(?:之前|前)','',value)
        value=re.sub('(?:一下|吧|啊|了)$','',value)
    return value

def risk_key(text):
    return re.sub('^(?:存在|目前|还有|注意|风险是)|(?:的)?(?:问题|故障|风险|阻塞)$','',normalize(text))

def put(c,mid,key,kind,text,owner,due):
    import radar
    if kind=='决议':
        from digest import decision_state
        if decision_state(text)!='confirmed':return
    if kind=='待办' and (not owner or owner=='我') and re.search('我来|我负责|我会|我将',text):
        speaker=c.execute('select speaker from lines where id=?',(key,)).fetchone()[0]
        if speaker and not speaker.startswith('发言人 ') and speaker!='未识别':owner=speaker
    if kind in ('待办','关键信息'):
        from editorial import written, useful
        if kind=='关键信息' and not useful(text):return
        text=written(text,task=kind=='待办') or text
    if kind=='风险与未决':
        if not re.search('风险|异常|故障|阻塞|受阻|延期|推迟|问题|缺少|待定|待确认|未定|未通过|未达成|无法|取消|撤回|撤销|否决|作废|推翻|不再采用|尚未|谁来|未解决|未决定|risk|blocked',text,re.I):
            return
        if re.search('没有问题|没问题|没有风险|无风险|不存在风险',text):return
        resolved=RESOLVED.fullmatch(text.strip())
        if resolved and not re.search('如果|假如|可能|预计|是否|尚未|还没|未能|没有|并非|不确定|吗|[?？]',text):
            topic=risk_key(resolved[1])
            old=c.execute("""select i.* from items i join lines l on l.id=i.line
                join lines src on src.id=? where l.m=? and i.kind='风险与未决' and i.state='待核对'
                and (l.start,l.id)<(src.start,src.id) and i.id not in (select id from human_items)
                order by l.start desc limit 128""",(key,mid)).fetchall()
            hits=[r for r in old if risk_key(r['text'])==topic]
            if len(topic)>=2 and len(hits)==1:
                c.execute("update items set state='已完成',evidence=? where id=?",(key,hits[0]['id']))
            return
    if kind=='待办' and re.fullmatch('(?:任务|安排|待办)(?:如下|是|呢)?[：:。！!]*',text):return
    if kind=='待办' and re.fullmatch(r'(?:需要|我来|请|记得|务必|我们)?(?:跟进|处理|负责|安排|确认|提交|完成|解决)(?:一下|这个|这件事)?[。！!]*',text):return
    if kind in ('待办','关键信息') and radar.progress(text) and re.search('进度|进展|已完成|已经完成|完成了|达到',text) and not re.search('我来|我会|我将|请|务必|需要',text):return
    if kind=='关键信息' and c.execute("select 1 from items where line=? and kind in ('待办','决议','风险与未决') and text=?",(key,text)).fetchone():return
    token=identity(kind,text,owner)
    old=c.execute("""select i.*,l.speaker,src.speaker current_speaker,
            i.id in (select id from human_items) edited from items i
            join lines l on l.id=i.line join lines src on src.id=?
            where l.m=? and i.kind=? order by i.id desc limit 256""",(key,mid,kind)).fetchall()
    for r in old:
        if r['owner']!=owner or identity(kind,r['text'],owner)!=token:continue
        if kind=='待办' and not owner and r['speaker']!=r['current_speaker']:continue
        if kind=='风险与未决' and r['state']=='已完成':continue
        if kind=='决议' and not r['edited'] and r['state']=='待核对':
            # The same words can ratify a proposal again after a reversal.
            from digest import timeline
            middle=c.execute("""select l.text from lines l join lines a on a.id=? join lines b on b.id=?
                where l.m=? and (l.start,l.id)>(a.start,a.id) and (l.start,l.id)<(b.start,b.id)
                order by l.start,l.id""",(r['line'],key,mid))
            if 0 in timeline([r['text']]+[line[0] for line in middle])[1]:continue
        if due!=r['due'] and (r['state']!='待核对' or r['edited'] or (due and r['due'])):continue
        if due and not r['due'] and not r['edited'] and r['state']=='待核对' and not r['evidence']:
            c.execute('update items set due=?,evidence=? where id=?',(due,key,r['id']))
        return
    c.execute("insert or ignore into items(line,kind,text,owner,due) values(?,?,?,?,?)",(key,kind,text,owner,due))

def ranked(rows):
    def score(r):
        return (r.get('state')!='已完成',r.get('state')=='已确认',
                bool(r.get('change') or r.get('evidence')),bool(r.get('progress')),
                bool(r.get('due'))+bool(r.get('owner')),
                bool(re.search('阻塞|延期|故障|无法|紧急|必须|优先',r['text'])),
                r.get('start',0),r['id'])
    return sorted(map(dict,rows),key=score,reverse=True)

def select(rows):
    rows=list(rows)
    counts=Counter()
    seen=set()
    newest={}
    for row in rows:
        r=dict(row)
        if r['kind']=='关键信息' and r['state']=='待核对' and not r.get('edited') and (name:=metric(r['text'])):
            key=(r.get('m'),name)
            newest[key]=max(newest.get(key,(-1,-1)),(r.get('start',0),r['id']))
    from digest import timeline
    by_meeting={}
    for row in rows:
        r=dict(row)
        if r['kind'] in ('决议','风险与未决'):
            by_meeting.setdefault(r.get('m'),[]).append(r)
    withdrawn=set()
    for group in by_meeting.values():
        group.sort(key=lambda r:(r.get('start',0),r['id']))
        _,stale=timeline([r['text'] for r in group])
        withdrawn.update(group[i]['id'] for i in stale)
    result=[]
    for r in ranked(rows):
        if r['id'] in withdrawn and r['state']=='待核对' and not r.get('edited'):continue
        kind=r['kind']
        if r['state']=='已忽略' or (kind=='风险与未决' and r['state']=='已完成'):continue
        if kind=='关键信息' and r['state']=='待核对' and not r.get('edited') and (name:=metric(r['text'])):
            if r['id']!=newest[(r.get('m'),name)][1]:continue
        group=(r.get('m'),kind)
        sig=group+(normalize(r['text']),r.get('owner'),r.get('due'),r.get('state'))
        if sig in seen or counts[group]>=LIMIT.get(kind,3):continue
        seen.add(sig)
        counts[group]+=1
        result.append(r)
    return result

def mark(rows):
    chosen={i['id'] for i in select(rows)}
    for r in rows:r['focus']=r['id'] in chosen
    return rows


def actionable_risk(text):
    return any(re.search('阻塞|受阻|异常|故障|延期|无法|失败|缺少|未完成|未解决|尚未|待确认|待定|未通过|不确定|风险|问题|隐患|错误|撤回|取消|否决|未决定',t)
               and not re.search('(?:没(?:有|啥|什么)?|不存在|无)(?:任何|其他|什么|明显|大)?(?:问题|风险)|(?:问题|风险).*(?:已解决|已修复|已解除)|(?:还有|有无|有没有|有什么|其他).{0,6}问题(?:吗|么|呢|没|没有|$)',t)
               for t in re.split('[。；，,!?！？]',text))


def compact_drafts(c,mid):
    # Only unlinked automatic drafts are eligible for reversible archival.
    import editorial
    rows=list(c.execute('''select i.*,l.start,l.text original from items i join lines l on l.id=i.line
        where l.m=? and i.state='待核对' and not exists(select 1 from human_items h where h.id=i.id)
        and not exists(select 1 from signal_cards s where s.target=i.id)''',(mid,)))
    candidates=[]
    for item in map(dict,rows):
        text=item['text']
        if item['kind']=='风险与未决' and not actionable_risk(text):
            continue
        if item['kind']=='待办':
            if editorial.filler_owner(item['owner']) or re.match('^(我|你|他|她|咱|这|那|它)',item['owner'] or ''):
                item['owner']=''
            if not editorial.valid_due(item['due'],item['original']):
                item['due']=''
            c.execute('update items set owner=?,due=? where id=?',(item['owner'],item['due'],item['id']))
            explicit=re.search('负责|承诺|记得|提醒|务必|待办|我来|我会|我将|必须|请.{0,8}(?:提交|发送|处理|安排|确认|跟进|整理)',item['original'])
            if not explicit and (not (item['due'] or item['owner']) or len(text)>65 or
                    re.search('比如|举例|如果|假设|我觉得|[?？]',text)):
                continue
        candidates.append(item)
    keep={r['id'] for r in select(candidates)}
    keep.update(r['id'] for r in candidates if r['kind']=='待办' and
                (r['due'] or re.search('负责|承诺|提醒|务必',r['text'])))
    hidden=[(r['id'],) for r in rows if r['id'] not in keep and not r['evidence']]
    c.executemany('insert or ignore into provisional_archive values(?)',hidden)
    c.executemany("update items set state='已忽略' where id=?",hidden)
