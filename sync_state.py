"""A cursor is valid for one renderer session and meeting. No server-side per-tab cache."""
from hashlib import sha256

# SQLite triggers keep the cursor transactionally consistent across the capture,
# tray, API and background workers. A rolled back write cannot advance a revision.
GROUPS={
    'notes':('notes','library'),
    'meetings':('meetings','rooms'),
    'reports':('reports','publications'),
    'items':('items','meetings'),
    'lines':('lines',),
    'signals':('signal_cards','library','calendar','lines','preferences','agent_pauses'),
    'history':('lines','items','agent_pauses','preferences','meetings'),
    'messages':('messages',),
    'voices':('voices',),
}
def setup(c):
    c.execute('create table if not exists ui_seq(name text primary key, seq integer not null default 0)')
    for key in (*GROUPS,'replaced'):
        c.execute('insert or ignore into ui_seq(name) values(?)',(key,))
    for table in sorted(set(sum(GROUPS.values(),()))):
        for action in ('insert','update','delete'):
            names=[g for g,tables in GROUPS.items() if table in tables]
            if table=='lines' and action!='insert':names+=['replaced','items']
            # Changes to progress signals affect the denormalized state of a work item.
            if table=='signal_cards':names.append('items')
            args=','.join("'"+key+"'" for key in names)
            c.execute(f"""create trigger if not exists ui_{table}_{action} after {action} on {table}
                begin update ui_seq set seq=seq+1 where name in ({args});end""")

class Cursor:
    def __init__(self,c,mid,token,since):
        signature=sha256((token+'|'+mid).encode()).hexdigest()[:20]
        self.now=dict(c.execute('select name,seq from ui_seq'))
        keys=(*GROUPS,'replaced','tail')
        self.now['tail']=c.execute('select ifnull(max(id),0) from lines').fetchone()[0]
        self.value=signature+'.'+'.'.join(str(self.now[k]) for k in keys)
        self.last={}
        parts=(since or '')[:360].split('.')
        if len(parts)==len(keys)+1 and parts[0]==signature and all(x.isascii() and x.isdigit() and len(x)<19 for x in parts[1:]):
            prior=dict(zip(keys,map(int,parts[1:])))
            if all(prior[k]<=self.now[k] for k in keys):self.last=prior
    def dirty(self,key):
        return self.last.get(key)!=self.now[key]
    def transcript(self,c,mid):
        if not self.dirty('lines'):return {}
        if self.dirty('replaced'):
            return {'lines':[dict(x) for x in c.execute('select * from lines where m=? order by start,id',(mid,))]}
        return {'newLines':[dict(x) for x in c.execute('select * from lines where id>? and m=? order by start,id',(self.last['tail'],mid))]}
