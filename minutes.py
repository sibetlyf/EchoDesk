"""Cited local context and verifiable task fields, independent of LLM generation."""
import re
import digest
import editorial
from analysis_engine import terms

def recall(c,mid,lines):
    """Use explicit history cues throughout the meeting, plus a recent context window."""
    from reply_context import topics
    title=c.execute("select title from meetings where id=?",(mid,)).fetchone()[0]
    def keywords(s):
        s=re.sub(r'(?i)[\w.-]+\.exe(?:\s+\d{1,2}:\d\d(?::\d\d)?)?', ' ', s)
        return terms(re.sub('然后|这个|那个|就是|还有|明天|后天|大家|的话|大概|一下|产品周会|即时会议|上次|本周|周五|今天|我们|负责|决定|需要|跟进|安排|提交|计划',' ',s))
    named={}
    for line in lines:
        text=line['text']
        for label in re.findall(r'《([^《》\n]{3,60})》',text):
            named[label.strip()]=3
        if re.search('上次|上回|之前|前次|上周|延续|历史|回顾|上期',text):
            for subject in topics(text):
                if 4<=len(subject)<=40:named.setdefault(subject,2)
    for subject in topics(title):
        if len(subject)>=4:named.setdefault(subject,1)
    names=[s for s in sorted(named,key=named.get,reverse=True) if len(s)>=3][:24]
    tokens=keywords(title+' '+' '.join(names)+' '+' '.join(x['text'][:200] for x in lines[-60:]))
    candidates={}
    select="""select m.id mid,m.title,m.created,l.id,l.text,l.speaker from lines l
        join meetings m on l.m=m.id join meetings active on active.id=?
        where m.status='已整理' and m.rowid<active.rowid """
    order=' order by m.rowid desc,l.start desc,l.id desc '
    def collect(query,args):
        for row in c.execute(query,args):candidates[row['id']]=dict(row)
    collect(select+order+'limit 1500',(mid,))
    if names:
        # Only bound quoted phrases enter the MATCH expression.
        expr=' OR '.join('"'+s.replace('"','""')+'"' for s in names)
        collect(select+'and l.id in (select rowid from reply_search where reply_search match ?)'+order+'limit 160',(mid,expr))
        for label in names[:8]:
            if named[label]==3:
                collect(select+'and m.title=?'+order+'limit 4',(mid,label))
    ranked=[]
    for row in candidates.values():
        match=keywords(row['text']+' '+row['title']) & tokens
        same='.exe' not in title.lower() and title==row['title'] and len(title)>3 and title not in ('即时会议','线下会议')
        direct=max((named[s] for s in names if s.casefold() in row['text'].casefold() or s==row['title']),default=0)
        if same or len(match)>=3 or direct>=2:
            ranked.append((len(match)+4*same+10*direct,row))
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
    # A later confirmed handoff updates the live task, but must not rewrite
    # the owner, due date or wording when a previous report is regenerated.
    if rows:
        restored=set()
        for change in c.execute('''select sc.target,t.old_text,t.old_owner,t.old_due,t.old_state
            from task_changes t join signal_cards sc on sc.id=t.card
            join meetings later on later.id=sc.mid join meetings here on here.id=?
            where t.applied=1 and later.rowid>here.rowid order by later.rowid,sc.id''',(mid,)):
            key=change['target']
            if key in rows and key not in restored:
                rows[key].update({k:change['old_'+k] for k in ('text','owner','due','state')})
                restored.add(key)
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
def template_sections(template):
    chunks=re.split(r'^[ \t]*#{1,4}[ \t]+([^\n#]{1,80})$',template,flags=re.M)
    return [(k.strip(),v) for k,v in zip(chunks[1::2],chunks[2::2])]

def table_layout(spec):
    """Read both Markdown table syntaxes, keeping column order and alignment."""
    from office import split_cells
    lines=spec.splitlines()
    for pos,line in enumerate(lines):
        text=line.strip()
        if '|' not in text:continue
        div=split_cells(lines[pos+1]) if pos+1<len(lines) else []
        aligned=bool(div) and all(re.fullmatch(':?-+:?',v) for v in div)
        if not aligned and not (text.startswith('|') and text.endswith('|')):continue
        fields=split_cells(text)
        if len(fields)>12 or not all(fields) or not fields:raise ValueError('请核对模板表头，最多 12 列且不能有空列')
        if aligned and len(div)!=len(fields):raise ValueError('模板表头和分隔行列数不一致')
        return fields,div if aligned else ['---']*len(fields)
    return None


def headings(cfg):
    sections=template_sections(cfg.get('template',''))
    custom=[k for k,_ in sections]
    if cfg['format']=='custom':
        if not custom:raise ValueError('自定义模板请每行写一个 ## 章节标题')
        if len(custom)>16 or len(set(custom))!=len(custom):raise ValueError('模板最多 16 个章节，请检查重复标题')
        for _,spec in sections:table_layout(spec)
        return custom
    return LAYOUTS[cfg['format']]

def assemble(c,mid,lines,cfg,draft,history):
    """AI can prioritize sources. Render final claims from retained quotes or structured fields."""
    from analysis_engine import terms
    titles=headings(cfg)
    if not cfg.get('recall',True):history=[]
    tasks=list(c.execute("""select i.*,l.id ref,l.start,i.id in (select id from human_items) edited from items i join lines l on i.line=l.id where l.m=? and i.state!='已忽略'
        order by l.start,l.id""",(mid,)))
    import focus_items
    actions=assignments(c,mid,cfg.get('recall',True))
    total_actions=len(actions)
    ids={x['id']:x for x in lines}
    analysis=cfg.get('analysis',[])
    claims={e['refs'][0]:e['title'] for e in analysis if e['kind']!='要点'}
    points=[e for e in analysis if e['kind']=='要点']
    saved=cfg.get('summaries',{})
    prose=editorial.summaries(draft or '',lines)
    if saved:
        prose.update(editorial.summaries('\n'.join(f'[{i}] {v}' for i,v in saved.items()),lines))
    def summary(i):
        return claims.get(i) or prose.get(str(i)) or editorial.written(ids[i]['text'])
    edited={t['id'] for t in tasks if t['edited']}
    for item in actions:
        if item['id'] in edited or item['line'] not in ids:continue
        if analysis:
            for e in analysis:
                if e['kind']=='待办' and item['line']==e['refs'][0] and item['text']==e['title']:
                    item['refs']=e['refs']
            continue
        if editorial.filler_owner(item['owner']):item['owner']=''
        original=ids[item['line']]['text']
        reminders=editorial.parse(original)
        if len(reminders)==1 and item['text'].strip('。') in original:
            item['text'],when=reminders[0]
            item['due']=item['due'] or when
        elif item['text'] in original:
            item['text']=editorial.written(item['text'],task=True) or item['text']
    all_ids=sorted(ids,key=lambda i:(ids[i]['start'],i))
    index={v:k for k,v in enumerate(all_ids)}
    texts=[ids[i]['text'] for i in all_ids]
    _,stale=digest.timeline(texts)
    # Respect explicit human overrides. Suppress obsolete auto-drafts before applying limits.
    tasks=focus_items.select(t for t in tasks if t['ref'] in ids and (
        t['kind']!='决议' or t['edited'] or any(e['kind']=='决议' and e['refs'][0]==t['ref'] for e in analysis) or t['state']=='已确认' or
        (index[t['ref']] not in stale and digest.decision_state(t['text'])=='confirmed')))
    actions=focus_items.select(actions)
    def overflow():
        extra=total_actions-len(actions)
        return f'\n\n另有 {extra} 条行动项，可在工作台查看。' if extra else ''
    proposed=[int(x) for x in re.findall(r'\[(\d{1,12})\]',draft)]
    ordered=list(dict.fromkeys([x for x in proposed if x in ids]+[i['ref'] for i in tasks]+list(ids)))
    selected=set()
    sections={}
    if cfg['format']=='custom':
        sections=dict(template_sections(cfg.get('template','')))
    from radar import progress
    changes={}
    for change in c.execute("""select sc.target,l.start,l.id,t.old_owner,t.old_due,t.old_state
            from signal_cards sc join task_changes t on sc.id=t.card join lines l on l.id=sc.line
            where sc.mid=? and t.applied=1 order by l.start,l.id""",(mid,)):
        changes.setdefault(change['target'],[]).append(change)
    attributed={}
    for action in actions:
        for ref in action['refs']:
            attributed.setdefault(ref,[]).append(action)
    def plain(text):
        return ' '.join((text or '').splitlines())
    def cells(values):
        return '| '+' | '.join(plain(v or '待确认').replace('|',r'\|') for v in values)+' |'
    def render(title,refs,task_section=False,point_text=None):
        spec=sections.get(title,'')
        layout=table_layout(spec)
        if not layout and '表格' not in spec:return None
        default=['事项','负责人','期限','状态','原文'] if task_section else ['原文','发言人','内容']
        fields,divider=layout or (default,['---']*len(default))
        lines=[cells(fields),cells(divider)]
        entries=actions if task_section else []
        for ref in refs:
            linked=attributed.get(ref,[])
            item=dict(linked[0]) if len(linked)==1 else dict(owner='',due='',state='')
            item.update(ref=ref,text=next(point_text) if point_text else summary(ref),progress=progress(ids[ref]['text']))
            # Attribute each progress statement as of its own timeline position.
            for change in changes.get(item.get('id'),[]):
                if (ids[ref]['start'],ref)<(change['start'],change['id']):
                    item.update(owner=change['old_owner'],due=change['old_due'],state=change['old_state'],change='')
                    break
            entries.append(item)
        for item in entries:
            i=item['ref'];selected.add(i)
            row=[]
            for label in fields:
                if re.search('负责人|责任人|执行人|指派|经办人|跟进人|认领人|负责方|(?i:owner|assignee)',label):value=item['owner']
                elif re.search('截止|期限|交付日|到期|完成时间|计划完成日|(?i:deadline|due date)',label):value=item['due']
                elif re.search('进度|进展|百分比|完成率|(?i:progress)',label):value=item.get('progress','')
                elif re.search('调整|变更|移交',label):value=item.get('change','')
                elif '状态' in label or label.lower()=='status':value=item['state']
                elif re.search('引用|依据|原文|来源|编号',label):value=citations(item) if task_section else '['+str(i)+']'
                elif re.search('发言人|说话人',label):value=ids[i]['speaker']
                elif re.search('时间戳|时刻',label):value=str(ids[i]['start']//16000)+' 秒'
                elif re.search('内容|事项|决议|行动|任务|风险|说明|摘要|结论|要点|问题|描述|待办|工作项|交付物|(?i:task|summary)',label):value=item['text']
                else:value=''
                row.append(value)
            lines.append(cells(row))
        return '\n'.join(lines)
    def quote(i):
        l=ids[i];selected.add(i)
        if cfg.get('concise') and i not in claims:
            return f"- [{i}] {plain(summary(i))}"
        if i in claims:
            return f"- [{i}] {plain(claims[i])}"
        return f"- [{i}] {plain(l['speaker']) or '发言人'} · {plain(summary(i))}"
    def history_block(title):
        if not history:return '未找到相关历史。'
        spec=sections.get(title,'')
        layout=table_layout(spec)
        if not layout and '表格' not in spec:return references(history)
        fields,divider=layout or (['会议','日期','发言人','内容','引用'],['---']*5)
        output=[cells(fields),cells(divider)]
        for ref in history:
            values=[]
            for field in fields:
                if re.search('引用|编号|依据|来源',field):value=f"[历史 {ref['id']}]"
                elif re.search('日期|时间',field):value=ref['created'][:10]
                elif re.search('发言人|说话人',field):value=ref['speaker']
                elif re.search('内容|原文|摘要|要点|结论',field):value=ref['text']
                elif re.search('会议|标题|主题',field):value=ref['title']
                else:value=''
                values.append(value)
            output.append(cells(values))
        return '\n'.join(output)
    def block(title):
        if re.search(r'历史|上次|前次',title):return history_block(title)
        if re.search(r'未决|风险|阻塞|问题|冲突|待确认|疑问',title):kind='风险与未决'
        elif re.search(r'决策|决定|决议|结论|共识',title):kind='决议'
        elif re.search(r'进度|进展|里程碑',title):
            matches=[]
            for i in ordered:
                text=re.sub(r'《[^》]*》','',ids[i]['text'])
                if progress(text) or (not re.search(r'预计|计划|目标|如果|是否|[？?]',text) and
                    re.search(r'正在推进|进展顺利|进度落后|已交|延期了|已延期|已启动|已上线|已暂停|已发|通过验收|验收通过|已验收|尚未完成|未完成',text)):
                    matches.append(i)
            # Retain the latest report for each linked task, even for late ASR results.
            targets={r[0]:r[1] for r in c.execute("select line,target from signal_cards where mid=? and kind='任务进度' and hidden=0 and target is not null",(mid,))}
            latest={}
            for i in sorted(matches,key=lambda i:(ids[i]['start'],i)):
                latest[('task',targets[i]) if i in targets else ('text',ids[i]['text'])]=i
            matches=sorted(matches if cfg['format']=='custom' else latest.values(),key=lambda i:(ids[i]['start'],i))[-5:]
            return render(title,matches) or '\n'.join(quote(i) for i in matches) or '未提及明确进度。'
        elif re.search(r'任务|行动|待办|下一步|计划|分工|跟进',title):
            selected.update(i for r in actions for i in r['refs'] if i in ids)
            return (render(title,[],task_section=True) or table(c,mid,actions).split('来源快照\n\n')[-1] or '暂无有据可查的待办。')+overflow()
        else:
            if points and re.search(r'重点|要点|内容|摘要|概述|议题|背景|讨论|总结',title):
                output=[]
                for e in points:
                    refs=e['refs']
                    selected.update(refs)
                    output.append('- '+' '.join(f'[{i}]' for i in refs)+' '+plain(e['title']))
                if title not in sections or not (table_layout(sections[title]) or '表格' in sections[title]):
                    return '\n'.join(output)
                return render(title,[e['refs'][0] for e in points],point_text=iter(e['title'] for e in points))
            votes=[index[i] for i in proposed if i in index]
            noise={n for n,t in enumerate(texts) if not editorial.useful(t)}
            if cfg.get('concise'):
                noise.update(n for n,t in enumerate(texts) if len(editorial.clean(t))<7 or
                             re.search(r'[?？]|(?:吗|呢|吧|那个|这个|就是|然后|或者是|呃|嗯|可能是|涉及的|的这个)[。！]*$',t)
                             or len(re.findall('那个|这个|就是|然后|可能|呃|嗯',t))>=3)
            highlights=[all_ids[i] for i in digest.highlights(texts,10 if len(texts)>=40 else 6,votes,noise)]
            if cfg.get('concise'):
                highlights=[i for i in highlights if index[i] not in noise][:5]
            keep=highlights if re.search(r'重点|要点|内容|摘要|概述|议题|背景|讨论|总结',title) else [i for i in ordered if terms(title)&terms(ids[i]['text'])]
            layout=render(title,keep)
            if layout:return layout
            if not keep:return '本次发言中未找到直接依据。'
            if not sections and ('表格' in cfg.get('template','') or '|' in cfg.get('template','')):
                selected.update(keep)
                return '| 原文 | 发言人 | 内容 |\n|---|---|---|\n'+'\n'.join(
                    '| ['+str(i)+'] | '+(ids[i]['speaker'] or '待确认').replace('|','\\|')+' | '+summary(i).replace('|','\\|').replace('\n',' ')+' |' for i in keep)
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
    if history and not cfg.get('concise') and cfg['format']!='custom' and not any('历史' in t for t in titles):
        body+='\n\n**历史参考 · 非本场决议**\n\n'+references(history).replace('\n','\n\n')
    audit={'headings':titles,'taskCount':total_actions,'shownTasks':len(actions),'progressCount':sum(bool(r['progress']) for r in actions),'total':len(lines),'quoted':sorted(selected),'badRefs':len(set(proposed)-set(ids)),
           'unresolved':sum(t['kind']=='待办' and not(t['owner'] and t['due']) for t in tasks),
           'history':len(history),'mode':'模型语义整理' if analysis else '本地整理' if not draft else '模型选句 · 本地核验'}
    return body,audit
