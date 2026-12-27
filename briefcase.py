"""Local context routing. Never index an unshared note or send library snippets to remote providers."""
import json,re,hashlib
from analysis_engine import terms

def setup(c):
 c.executescript("""
 create table if not exists library(nid integer primary key references notes(id) on delete cascade,kind text not null);
 create table if not exists unlinked(nid integer primary key references notes(id) on delete cascade);
 create table if not exists report_scores(mid text primary key references meetings(id) on delete cascade, audit text);
 create table if not exists agent_events(id integer primary key, mid text references meetings(id) on delete cascade,step text,detail text,created text default(datetime('now','localtime')));
 """)
def event(c,mid,step,detail):
 c.execute('insert into agent_events(mid,step,detail) values(?,?,?)',(mid,step,detail))
 c.execute('delete from agent_events where id<(select max(id)-3000 from agent_events)')
def share(c,nid,enabled):
 if enabled:
  if not c.execute('select 1 from notes where id=?',(nid,)).fetchone():raise ValueError('笔记不存在')
  c.execute('delete from unlinked where nid=?',(nid,))
  c.execute("insert or replace into library values(?,'手动')",(nid,))
 else:
  c.execute("delete from library where nid=?",(nid,))
  c.execute("insert or ignore into unlinked values(?)",(nid,))
def docs(c,query='',exclude=None,limit=8):
 tokens=terms(query)
 result=[]
 for n in c.execute("""select n.id,n.title,n.body,n.meeting,n.updated,l.kind,n.version from library l join notes n on n.id=l.nid
    where n.meeting is null or n.meeting!=? order by n.updated desc,n.id desc""",(exclude or '',)):
  chunks=[s.strip() for s in n['body'].splitlines() if s.strip()] or ['']
  def score(s):
   if not query:return 0
   return len(tokens&terms(s))+(8 if query.lower() in s.lower() else 0)
  head=score(n['title'])
  best=max(chunks[:500],key=score)
  rank=head*2+score(best)
  if query and rank<min(2,len(tokens) or 1):continue
  result.append(dict(id=n['id'],title=n['title'],mid=n['meeting'],excerpt=best[:260],kind=n['kind'],rank=rank,version=n['version']))
 return sorted(result,key=lambda x:-x['rank'])[:limit]
def context(c,mid,query=''):
 meeting=c.execute("select title,status from meetings where id=?",(mid,)).fetchone()
 if not meeting:raise ValueError('会议已删除')
 recent=list(c.execute('select id,text,speaker from lines where m=? order by start desc,id desc limit 8',(mid,)))
 topic=meeting['title']
 if topic in ('即时会议','线下会议','计划会议'):topic=''
 focus=' '.join([query,topic]+[x['text'][:90] for x in recent[:4]]).strip()
 library=docs(c,focus,mid,4) if focus else []
 origins={d['mid'] for d in library if d['mid']}
 pending=[]
 words=terms(focus)
 for r in c.execute("""select l.m,l.id,i.text,i.owner,i.due,i.state,m.title from items i join lines l on l.id=i.line join meetings m on m.id=l.m
    where l.m!=? and i.kind='待办' and i.state not in ('已忽略','已完成') order by i.id desc limit 500""",(mid,)):
  if r['m'] in origins or r['title']==topic or len(words&terms(r['text']+' '+r['title']))>=3:
   pending.append(dict(r))
   if len(pending)>=5:break
 return {'title':meeting['title'],'status':meeting['status'],'docs':library,'tasks':pending,'recent':[dict(l) for l in recent[:4]]}
def predictions(c,mode,mid='',prefix='',note=''):
 first=prefix.strip()
 if len(first)>200:return []
 candidates=[]
 def suggest(s):
  if s and s not in candidates and s!=first:candidates.append(s)
 if mode=='note':
  for s in ['将选区改成简短的行动清单','根据笔记提取负责人和期限','保留所有数字，润色选区','这份笔记还有哪些问题待确认？']:suggest(s)
 elif mode=='canvas':
  for s in ['按负责人分组显示任务进度','按时间顺序排列决策和变更','把风险和对应行动放在一起']:suggest(s)
 elif mode=='template':
  for s in ['## 决策\n## 待办\n## 风险','## 项目进度\n## 阻塞\n## 下一步','## 议题\n## 结论\n## 行动项']:suggest(s)
 elif mode=='library':
  for s in ['上次会议确定了什么？','哪些任务仍未完成？','近期有哪些风险？']:suggest(s)
 if mid and mode in ('ask','canvas','search','voice'):
  for item in c.execute("""select i.text,i.owner,i.due,i.kind from items i join lines l on i.line=l.id
    where l.m=? and i.state not in ('已忽略','已完成') order by l.start desc,i.id desc limit 4""",(mid,)):
   if item['kind']=='待办' and item['owner']:suggest(item['owner']+'负责哪些任务，截止时间是什么？')
   if item['kind']=='风险与未决':suggest('风险“'+item['text'][:18]+'”有解决方案吗？')
  prev=c.execute("select question from messages where mid=? order by id desc limit 1",(mid,)).fetchone()
  if prev:suggest('关于“'+prev[0][:18]+'”，哪些结论有原文依据？')
 if mode in ('ask','search','library','voice'):
  for doc in docs(c,first,limit=2) if first or mode=='library' else []:suggest('关于'+doc['title'][:24]+'，之前有哪些决定？')
  for s in ['刚才决定了什么？请引用原文','谁负责下一步，什么时候交付？','待办有哪些？','哪些风险尚未解决？','上次会议的计划发生了什么变化？','请整理当前结论和仍需确认的问题']:suggest(s)
 if first:
  direct=[s for s in candidates if s.startswith(first)]
  if direct:return direct[:3]
  matched=[s for s in candidates if first in s or terms(first)&terms(s)]
  if matched:return matched[:3]
  if first.endswith(('？','。','！','?')):return []
  return [first+s for s in (['，保留人名、数字和原意','，并列出修改理由'] if mode=='note' else ['，请附原文依据','，还有哪些待确认的问题？'])]
 return candidates[:3]
