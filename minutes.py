"""Cited local context and verifiable task fields, independent of LLM generation."""
import re
from analysis_engine import terms

def recall(c,mid,lines):
    title=c.execute("select title from meetings where id=?",(mid,)).fetchone()[0]
    def keywords(s):
        return terms(re.sub('产品周会|即时会议|上次|本周|周五|今天|我们|负责|决定|需要|跟进|安排|提交|计划',' ',s))
    tokens=keywords(title+' '+' '.join(x['text'][:200] for x in lines[-60:]))
    ranked=[]
    for row in c.execute("""select m.id mid,m.title,m.created,l.id,l.text,l.speaker from lines l
        join meetings m on l.m=m.id join meetings active on active.id=?
        where m.id<>active.id and m.status='已整理' and m.rowid<active.rowid
        order by m.rowid desc,l.start desc limit 1500""",(mid,)):
        match=keywords(row['text']+' '+row['title']) & tokens
        same=title==row['title'] and len(title)>3 and title not in ('即时会议','线下会议')
        if same or len(match)>=3:
            ranked.append((len(match)+4*same,dict(row)))
    return [r for _,r in sorted(ranked,key=lambda pair:-pair[0])[:3]]

def assignments(c,mid,recall=True):
    """One row per task mentioned here. Retain only source IDs in this meeting."""
    rows={x['id']:dict(x,refs=[x['line']],ref=x['line'],progress='',change='') for x in c.execute(
        """select i.* from items i join lines l on l.id=i.line where l.m=? and i.kind='待办'
        and i.state!='已忽略' order by l.start,l.id""",(mid,))}
    for row in rows.values():
        if row['evidence']:row['refs'].append(row['evidence'])
    for r in c.execute("""select i.*,sc.kind signal,sc.line src,sc.value mentioned,
            change.old_owner,change.old_due,change.new_owner,change.new_due
        from signal_cards sc join lines l on sc.line=l.id join items i on i.id=sc.target
        join lines first on first.id=i.line left join task_changes change on change.card=sc.id
        where sc.mid=? and sc.hidden=0 and sc.kind in ('任务进度','已调整任务','任务调整')
        and i.kind='待办' and i.state!='已忽略' and (first.m=? or ?)
        order by l.start,l.id,sc.id""",(mid,mid,recall)):
        item=rows.setdefault(r['id'],dict(r,refs=[],ref=r['src'],progress='',change=''))
        if r['src'] not in item['refs']:item['refs'].append(r['src'])
        if r['signal']=='任务进度':item['progress']=r['mentioned']
        elif r['signal']=='任务调整':item['change']='待核对 · '+r['mentioned']
        else:
            old=' · '.join(x for x in (r['old_owner'],r['old_due']) if x)
            item['change']=(old or '未指定')+' → '+r['mentioned']
    return list(rows.values())

def citations(item):
    return ' '.join('['+str(i)+']' for i in item['refs'])

def table(c,mid,rows=None):
    def clean(v):
        return str(v or '待确认').replace('|',r'\|').replace('\n',' ')
    if rows is None:rows=assignments(c,mid)
    if not rows:return ''
    fields=['text','owner','due','state']
    headers=['原文','事项','负责人','期限','状态']
    for field,title in [('progress','提及进度'),('change','调整')]:
        if any(row[field] for row in rows):
            fields.append(field);headers.append(title)
    return '\n\n### 行动项 · 来源快照\n\n| '+' | '.join(headers)+' |\n|'+'---|'*len(headers)+'\n'+'\n'.join(
       '| '+citations(row)+' | '+' | '.join(clean(row[k]) for k in fields)+' |' for row in rows)

def references(history):
    return '\n'.join(f"[历史 {r['id']}] {r['title']} · {r['created'][:10]} · {r['text'][:160]}" for r in history)

def checked(draft,lines,template):
    """Require quotes, known references and supported dates before accepting a draft."""
    by_id={str(row['id']):row for row in lines}
    source='\n'.join(row['text'] for row in lines)
    refs=re.findall(r'\[(\d+)\]',draft)
    time_tokens=r'(?:下个?月|上个?月|月底|月初|明天|后天|今天|本周|下周|周[一二三四五六日]|星期[一二三四五六日]|\d+(?:[年月日号点时分万亿%]|:\d+))'
    bad_date=any(tok not in source for tok in re.findall(time_tokens,draft))
    if refs and not bad_date and all(x in by_id for x in refs) and len(lines)>=4:
        return '### AI 纪要 · 请核对\n\n'+draft
    # Small models can invent plans for sparse input. Keep the actual speakers and exact quotes.
    chosen=list(dict.fromkeys([r for r in refs if r in by_id]+list(by_id)))[:12]
    rows=[by_id[i] for i in chosen]
    def clean(v):return v.replace('|','\\|').replace('\n',' ')
    if '表' in template or '|' in template:
        return '### 原文要点\n\n| 引用 | 发言人 | 内容 |\n|---|---|---|\n'+'\n'.join(
            f"| [{r['id']}] | {clean(r['speaker'] or '待确认')} | {clean(r['text'][:280])} |" for r in rows)
    return '### 原文要点\n\n'+'\n'.join(f"- [{r['id']}] {r['speaker']} · {r['text'][:280]}" for r in rows)

LAYOUTS={'standard':['会议要点','确认决策','行动项','风险与未决'],
         'actions':['行动项','待确认信息'],'project':['项目进度','关键决策','阻塞与风险','下一步']}
def headings(cfg):
    template=cfg.get('template','')
    custom=[x.strip() for x in re.findall(r'^\s*#{1,4}\s+([^\n#]{1,80})$',template,re.M)]
    if cfg['format']=='custom':
        if not custom:raise ValueError('自定义模板请每行写一个 ## 章节标题')
        if len(custom)>16 or len(set(custom))!=len(custom):raise ValueError('模板最多 16 个章节，请检查重复标题')
        return custom
    return LAYOUTS[cfg['format']]

def assemble(c,mid,lines,cfg,draft,history):
    """AI can prioritize sources. Render final claims from retained quotes or structured fields."""
    from analysis_engine import terms
    titles=headings(cfg)
    tasks=list(c.execute("""select i.*,l.id ref from items i join lines l on i.line=l.id where l.m=? and i.state!='已忽略'
        order by l.start,l.id""",(mid,)))
    actions=assignments(c,mid,cfg.get('recall',True))
    ids={x['id']:x for x in lines}
    proposed=[int(x) for x in re.findall(r'\[(\d{1,12})\]',draft)]
    ordered=list(dict.fromkeys([x for x in proposed if x in ids]+[i['ref'] for i in tasks]+list(ids)))
    selected=set()
    sections={}
    if cfg['format']=='custom':
        chunks=re.split(r'^[ \t]*#{1,4}[ \t]+([^\n#]{1,80})$',cfg.get('template',''),flags=re.M)
        sections={k.strip():v for k,v in zip(chunks[1::2],chunks[2::2])}
    def plain(text):
        return ' '.join((text or '').splitlines())
    def cells(values):
        return '| '+' | '.join(plain(v or '待确认').replace('|',r'\|') for v in values)+' |'
    def render(title,refs):
        spec=sections.get(title,'')
        header=re.search(r'^\s*\|([^\n]+)\|\s*$',spec,re.M)
        if not header and '表格' not in spec:return None
        assignments=bool(re.search('任务|行动|待办|下一步|计划|分工|跟进',title))
        fields=[v.strip() for v in header[1].split('|')] if header else (['事项','负责人','期限','状态','原文'] if assignments else ['原文','发言人','内容'])
        if not fields or len(fields)>12 or not all(fields):raise ValueError("请核对模板表头，最多 12 列")
        lines=[cells(fields),cells(['---']*len(fields))]
        entries=actions if assignments else [dict(ref=i,text=ids[i]['text'],owner='',due='',state='') for i in refs]
        for item in entries:
            i=item['ref'];selected.add(i)
            row=[]
            for label in fields:
                if re.search('负责人|责任人|执行人|指派',label):value=item['owner']
                elif re.search('截止|期限|交付日|到期',label):value=item['due']
                elif re.search('进度|进展|百分比',label):value=item.get('progress','')
                elif re.search('调整|变更|移交',label):value=item.get('change','')
                elif '状态' in label:value=item['state']
                elif re.search('引用|依据|原文|来源|编号',label):value=citations(item) if assignments else '['+str(i)+']'
                elif re.search('发言人|说话人',label):value=ids[i]['speaker']
                elif re.search('时间戳|时刻',label):value=str(ids[i]['start']//16000)+' 秒'
                elif re.search('内容|事项|决议|行动|任务|风险|说明|摘要|结论|要点|问题|描述|待办',label):value=item['text']
                else:value=''
                row.append(value)
            lines.append(cells(row))
        return '\n'.join(lines)
    def quote(i):
        l=ids[i];selected.add(i)
        return f"- [{i}] {plain(l['speaker']) or '发言人'} · {plain(l['text'])}"
    def block(title):
        if re.search(r'未决|风险|阻塞|问题|冲突|待确认|疑问',title):kind='风险与未决'
        elif re.search(r'决策|决定|决议|结论|共识',title):kind='决议'
        elif re.search(r'任务|行动|待办|下一步|计划|分工|跟进',title):
            selected.update(i for r in actions for i in r['refs'] if i in ids)
            return render(title,[]) or table(c,mid,actions).split('来源快照\n\n')[-1] or '暂无有据可查的待办。'
        elif re.search(r'进度|进展|里程碑',title):
            matches=[i for i in ordered if re.search(r'完成|推进|进展|进度|已交|延期|启动|上线|暂停|已发|%|验收',ids[i]['text'])]
            return render(title,matches) or '\n'.join(quote(i) for i in matches) or '未提及明确进度。'
        elif re.search(r'历史|上次|前次',title):return references(history) or '未找到相关历史。'
        else:
            # Round-robin across the call prevents the first chunk from using
            # every slot. Model-selected evidence still leads within each window.
            all_ids=list(ids)
            index={v:k for k,v in enumerate(all_ids)}
            bins=[[] for _ in range(10)]
            for i in ordered:bins[index[i]*10//max(1,len(index))].append(i)
            highlights=[group[0] for group in bins if group] if len(ordered)>10 else ordered
            keep=highlights if re.search(r'重点|要点|内容|摘要|概述|议题|背景|讨论|总结',title) else [i for i in ordered if terms(title)&terms(ids[i]['text'])]
            layout=render(title,keep)
            if layout:return layout
            if not keep:return '本次发言中未找到直接依据。'
            if not sections and ('表格' in cfg.get('template','') or '|' in cfg.get('template','')):
                selected.update(keep)
                return '| 原文 | 发言人 | 内容 |\n|---|---|---|\n'+'\n'.join(
                    '| ['+str(i)+'] | '+(ids[i]['speaker'] or '待确认').replace('|','\\|')+' | '+ids[i]['text'].replace('|','\\|').replace('\n',' ')+' |' for i in keep)
            return '\n'.join(quote(i) for i in keep)
        refs=list(dict.fromkeys(r['ref'] for r in tasks if r['kind']==kind))
        layout=render(title,refs)
        if layout:return layout
        results=[quote(i) for i in refs]
        if '待确认' in title:
            for t in tasks:
                missing='、'.join(n for n in ['负责人' if not t['owner'] else '', '期限' if not t['due'] else ''] if n)
                if t['kind']=='待办' and missing:
                    selected.add(t['ref']);results.append(f"- [{t['ref']}] 缺少{missing}")
        return '\n'.join(results) or '无明确记录。'
    body='\n\n'.join('## '+title+'\n\n'+block(title) for title in titles)
    if history and cfg['format']!='custom' and not any('历史' in t for t in titles):
        body+='\n\n**历史参考 · 非本场决议**\n\n'+references(history).replace('\n','\n\n')
    audit={'headings':titles,'taskCount':len(actions),'progressCount':sum(bool(r['progress']) for r in actions),'total':len(lines),'quoted':sorted(selected),'badRefs':len(set(proposed)-set(ids)),
           'unresolved':sum(t['kind']=='待办' and not(t['owner'] and t['due']) for t in tasks),
           'history':len(history),'mode':'原文提取' if not draft else '模型选句 · 原文核验'}
    return body,audit
