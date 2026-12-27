"""Fast offline lookup restricted to documents shared with the knowledge library."""
import re
from analysis_engine import terms

def setup(c):
    # External content avoids duplicating private text. Linked rows are removed from
    # the index in the very same transaction as an edit, unshare, or document delete.
    c.executescript("""
    create view if not exists published_text as
        select n.id,n.title,n.body from notes n join library l on l.nid=n.id;
    create virtual table if not exists published_search using fts5(
        title,body,content='published_text',content_rowid='id',tokenize='trigram');
    -- On bundled SQLite 3.45.3 FTS secure-delete can corrupt multi-page postings
    -- when replacing a long note. Use standard transactional tombstones.
    insert into published_search(published_search,rank) values('secure-delete',0);
    create trigger if not exists published_add after insert on library begin
        insert into published_search(rowid,title,body) select id,title,body from notes where id=new.nid;
    end;
    create trigger if not exists published_remove before delete on library begin
        insert into published_search(published_search,rowid,title,body)
        select 'delete',id,title,body from notes where id=old.nid;
        delete from live_jobs where line in (select line from grounding where note=old.nid);
        delete from signal_cards where note=old.nid;
    end;
    create trigger if not exists published_forget before delete on notes begin
        delete from library where nid=old.id;
    end;
    create trigger if not exists published_edit after update of body,title on notes
        when exists(select 1 from library where nid=old.id) begin
        insert into published_search(published_search,rowid,title,body) values('delete',old.id,old.title,old.body);
        insert into published_search(rowid,title,body) values(new.id,new.title,new.body);
        delete from live_jobs where line in (select line from grounding where note=old.id);
        delete from signal_cards where note=old.id;
    end;
    create table if not exists search_schema (revision integer primary key);
    """)
    with c:
        if not c.execute('select 1 from search_schema where revision=2').fetchone():
            c.execute("insert into published_search(published_search) values('rebuild')")
            c.execute("insert into search_schema values(2)")

NOISE=re.compile(r'帮我|请问|一下|提到|上次|之前|会议|那份|那篇|关于|文档|资料|文件|是什么|什么时候|哪一个|里面|需要|我们|怎么|刚才|查找|参照|参考|报告说|看看')
GENERIC=re.compile(r'我负责|来负责|负责|我来|我会|请你|我们|我将|麻烦|帮忙|跟进|提交|整理|核对|安排|完成|目前|进度|已经|达到|一下|尽快|交付给|周[一二三四五六日天]|星期[一二三四五六日天]|今天|明天|后天|上午|下午|晚上|报告|方案|工作|任务|内容|相关|关于|具体|时候|何时|哪份|提及|可以|本场')
def subject_terms(text):
    """Ignore identical assignment scaffolding when looking for supporting evidence."""
    return terms(GENERIC.sub(' ',NOISE.sub(' ',text)))
def phrases(text):
    chunks=re.findall(r'[\u4e00-\u9fffA-Za-z0-9]+',NOISE.sub(' ',text[:850]).lower())
    return [s for s in chunks if len(s)>=3]
def expression(query):
    # MATCH has its own grammar. Only allow quoted words derived from plain text.
    tokens=[]
    for chunk in phrases(query):
        if len(chunk)<=36:tokens.append(chunk)
        tokens.extend(chunk[i:i+3] for i in range(len(chunk)-2))
    unique=list(dict.fromkeys(tokens))[:48]
    return ' OR '.join('"'+v+'"' for v in unique)

def find(c,query='',exclude=None,limit=8,live=False):
    query=query.strip()
    limit=max(1,min(100,int(limit)))
    expr=expression(query)
    if not expr and live and len(query)>80:return []
    if expr:
        rows=c.execute("""select n.id,n.title,n.meeting,l.kind,n.version,
                   snippet(published_search,1,'','','…',62) excerpt
                   from published_search join notes n on n.id=published_search.rowid
                   join library l on n.id=l.nid
                   where published_search match ? and (n.meeting is null or n.meeting!=?)
                   order by rank limit ?""",(expr,exclude or '',max(12,limit*3)))
    else:
        # Two-character Chinese names do not form a trigram. Keep exact substring
        # support with an excerpt around the occurrence, including for long notes.
        small=query.casefold()
        rows=c.execute("""select n.id,n.title,n.meeting,l.kind,n.version,
             substr(n.body,max(1,instr(lower(n.body),?)-62),220) excerpt
             from library l join notes n on n.id=l.nid
             where (n.meeting is null or n.meeting!=?) and (?='' or instr(lower(n.title),?) or instr(lower(n.body),?))
             order by n.updated desc,n.id desc limit ?""",(small,exclude or '',small,small,small,limit))
    tokens=terms(query)
    subject=subject_terms(query) if live else set()
    named=re.findall(r'《([^》]{2,100})》',query) if live else []
    result=[]
    for row in rows:
        head=row['title'];snippet=row['excerpt'] or ''
        parts=[s.strip() for s in snippet.splitlines() if s.strip()] or ['']
        best=max(parts,key=lambda s:len(terms(s)&tokens))
        head_overlap=len(terms(head)&tokens)
        overlap=len(terms(best)&tokens)
        exact=len(head)>=3 and head.casefold() in query.casefold()
        if live:
            if named and not any(title.casefold() in (head+' '+best).casefold() for title in named):continue
            if not exact:
                common=subject & subject_terms(head+' '+best)
                if len(common)<2 and not any(len(t)>=4 and not t.isdecimal() for t in common):continue
        rank=2*head_overlap+overlap+12*exact
        result.append(dict(id=row['id'],title=head,mid=row['meeting'],kind=row['kind'],version=row['version'],
                        excerpt=best[:260],rank=rank))
    return sorted(result,key=lambda x:-x['rank'])[:limit]
