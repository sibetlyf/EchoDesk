"""Portable Markdown workspace. No user-supplied absolute paths or database uploads."""
import hashlib, json, os, re, threading, time, uuid, zipfile, sqlite3
from pathlib import Path
from datetime import datetime
from contextlib import closing

lock=threading.RLock()
MAX=4_000_000

def setup(c):
    c.executescript("""
    create table if not exists notebook(
      nid integer primary key references notes(id) on delete cascade,
      uid text unique not null, folder text default '', file text default '',
      stamp text default '', rev integer default 0, sync integer default 0);
    create table if not exists note_trash(
      id integer primary key, title text, body text, meeting text, folder text, uid text,
      file text, stamp text, removed text default(datetime('now','localtime')));
    create trigger if not exists notebook_create after insert on notes begin
      insert or ignore into notebook(nid,uid) values(new.id,lower(hex(randomblob(16))));
    end;
    create trigger if not exists notebook_remove before delete on notes begin
      insert into note_trash(title,body,meeting,folder,uid,file,stamp)
       select old.title,old.body,old.meeting,folder,uid,file,stamp from notebook where nid=old.id;
    end;
    insert or ignore into notebook(nid,uid) select id,lower(hex(randomblob(16))) from notes;
    create table if not exists captures(id integer primary key, kind text, body text, tag text, source text,
       created text default(datetime('now','localtime')), archived integer default 0);
    create table if not exists boards(nid integer primary key references notes(id) on delete cascade,
       value text,version integer default 1);
    create table if not exists studios(nid integer primary key references notes(id) on delete cascade,
       value text,version integer default 1);
    create table if not exists vault_prefs(k text primary key,v text);
    create table if not exists sync_base(remote text,uid text,sha text,primary key(remote,uid));
    """)

def safe(root,name):
    p=root/name
    if not p.resolve().is_relative_to(root.resolve()) or p.is_symlink():
        raise ValueError('工作区路径越界')
    return p

def clean(s):
    text=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',s).strip('. ')[:52].rstrip('. ')
    if not text or re.fullmatch(r'(?i:con|prn|aux|nul|com\d|lpt\d)(\..*)?',text):return '_'+text
    return text

def folder(s):
    parts=[clean(x) for x in s.strip().split('/') if x.strip()]
    if len(parts)>5 or len('/'.join(parts))>100:raise ValueError('目录过深或过长')
    return '/'.join(parts)

def sha(data):return hashlib.sha256(data).hexdigest()
def read(p):
    if not p.exists():return None
    if p.stat().st_size>MAX*4:raise ValueError('文件超过 16 MB')
    return p.read_bytes()

def atomic(p,data):
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_name('.'+uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_bytes(data)
        os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)

def rows(c):
    return [dict(r) for r in c.execute('select n.id,n.title,n.body,n.version,n.meeting,b.* from notes n join notebook b on b.nid=n.id')]

class StaleNote(ValueError):pass

def write_note(c,r,body,title=None,meeting=...):
    if len(body)>MAX:raise ValueError('笔记过长')
    c.execute('''insert or ignore into note_history(note,version,title,body,updated)
                 select id,version,title,body,updated from notes where id=?''',(r['id'],))
    c.execute('delete from note_history where note=? and version not in (select version from note_history where note=? order by version desc limit 10)',(r['id'],r['id']))
    if not c.execute("""update notes set title=?,body=?,meeting=case when ? then meeting else ? end,version=version+1,updated=datetime('now','localtime')
        where id=? and version=?""",(title or r['title'],body,meeting is ...,None if meeting is ... else meeting,r['id'],r['version'])).rowcount:
        raise StaleNote('笔记在其他窗口已更改，请刷新')

def reconcile(db,root,external=False,resolve=None):
    """Use a base hash. Divergent edits are never accepted silently."""
    with lock:
        root.mkdir(exist_ok=True,parents=True)
        with db() as c:
            docs=rows(c) if external else [dict(r) for r in c.execute('select n.id,n.title,n.body,n.version,b.* from notes n join notebook b on n.id=b.nid where b.rev!=n.version')]
            removed=c.execute("select * from note_trash where file!=''").fetchall()
        conflicts=[]
        for t in removed:
            p=safe(root,t['file'])
            content=read(p)
            if content is not None and sha(content)==t['stamp']:p.unlink()
            with db() as c:c.execute("update note_trash set file='' where id=?",(t['id'],))
        for r in docs:
            name=(r['folder']+'/' if r['folder'] else '')+clean(r['title'])+'--'+r['uid']+'.md'
            dest=safe(root,name)
            prior=safe(root,r['file']) if r['file'] else dest
            old=read(prior)
            snapshot=r['body'].encode()
            if old is not None and sha(old)!=r['stamp'] and old!=snapshot:
                mode=(resolve or {}).get('choice') if (resolve or {}).get('id')==r['id'] else ''
                if mode and ((resolve or {}).get('hash')!=sha(old) or resolve.get('version')!=r['version']):
                    raise ValueError('文件又发生了变化，请重新比较')
                if mode=='disk':
                    with db() as c:write_note(c,r,old.decode('utf-8-sig'))
                    snapshot=old;r['version']+=1
                elif mode=='both':
                    with db() as c:c.execute('insert into notes(title,body) values(?,?)',(r['title']+' · 外部副本',old.decode('utf-8-sig')))
                else:
                    conflicts.append(dict(id=r['id'],title=r['title'],hash=sha(old),version=r['version'],preview=old.decode('utf-8-sig','replace')[:1400]))
                    continue
            if prior!=dest and dest.exists() and read(dest)!=snapshot:raise ValueError('目标文件已存在，请先移动该文件')
            if prior!=dest or old!=snapshot:atomic(dest,snapshot)
            if prior!=dest and old is not None and read(prior)==old:prior.unlink()
            if r['rev']!=r['version'] or r['file']!=name or r['stamp']!=sha(snapshot):
                with db() as c:c.execute('update notebook set file=?,stamp=?,rev=? where uid=?',(name,sha(snapshot),r['version'],r['uid']))
        return conflicts

def backup(db,base,manual=False):
    with lock:
        dest=base/'backups';dest.mkdir(parents=True,exist_ok=True)
        name=datetime.now().strftime('%Y%m%d-%H%M%S-%f.zip' if manual else '%Y%m%d-auto.zip')
        p=safe(dest,name)
        if p.exists():return name
        tmp=p.with_suffix('.tmp')
        with db() as c:
            docs=rows(c)
            marks=[dict(x) for x in c.execute('select * from captures')]
            studios=[dict(x) for x in c.execute("select * from studios")]
            boards=[dict(x) for x in c.execute('select * from boards')]
        if not manual and not docs and not marks:return ''
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('index.json',json.dumps(dict(notes=docs,captures=marks,boards=boards,studios=studios),ensure_ascii=False))
            for item in (base/'assets').glob('*'):
                if item.is_file() and not item.is_symlink():z.write(item,'assets/'+item.name)
        os.replace(tmp,p)
        for old in sorted(dest.glob('*-auto.zip'))[:-7]:old.unlink()
        return name

def restore(db,base,name):
    if not re.fullmatch(r'\d{8}-(?:auto|\d{6}-\d{6})\.zip',name):raise ValueError('无效备份')
    with lock,zipfile.ZipFile(safe(base/'backups',name)) as z,db() as c:
        data=json.loads(z.read('index.json'));ids={}
        for item in data['notes']:
            nid=c.execute('insert into notes(title,body) values(?,?)',(item['title'],item['body'])).lastrowid
            c.execute('update notebook set folder=? where nid=?',(folder('恢复/'+item['folder']) if len(item['folder'])<90 and item['folder'].count('/')<4 else '恢复',nid))
            ids[item['id']]=nid
        for b in data.get('boards',[]):
            if b['nid'] in ids:c.execute('insert into boards(nid,value) values(?,?)',(ids[b['nid']],b['value']))
        for b in data.get('studios',[]):
            if b['nid'] not in ids:continue
            scene=json.loads(b['value'])
            for card in scene['a']:
                src=str(card.get('src',''))
                if src.isdecimal() and int(src) in ids:card['src']=str(ids[int(src)])
                else:card.pop('src',None)
            c.execute('insert into studios(nid,value) values(?,?)',(ids[b['nid']],json.dumps(scene,ensure_ascii=False)))
        for x in data.get('captures',[]):
            c.execute('insert into captures(kind,body,tag,source,created,archived) values(?,?,?,?,?,?)',tuple(x[k] for k in ('kind','body','tag','source','created','archived')))
        for f in z.namelist():
            if re.fullmatch(r'assets/[a-f0-9]{64}\.[a-z0-9]+',f):
                p=safe(base,f)
                if not p.exists():
                    raw=z.read(f)
                    if sha(raw)==p.stem:atomic(p,raw)
        return len(ids)


def file_asset(base,f):
    raw=f.read(24*1024**2+1)
    if not raw or len(raw)>24*1024**2:raise ValueError('请选择 24 MB 内的附件')
    ext=Path(f.filename or '').suffix.lower()
    if ext not in ('.png','.jpg','.jpeg','.gif','.webp','.pdf','.webm','.wav','.mp3','.m4a','.md','.txt','.docx','.xlsx','.pptx','.csv','.zip'):
        raise ValueError('不支持该附件，请选图片、音频、文档或 ZIP')
    key=sha(raw)+ext
    atomic(safe(base,'assets/'+key),raw)
    return key

def process(db,base,d):
    root=base/'Markdown';action=d.get('action');key=d.get('id')
    if action in ('compare','sync'):
        from note_git import exchange
        if reconcile(db,root,True):raise ValueError('请在文件面板先解决本地文件变动')
        return exchange(db,base,d['url'].strip(),action,d.get('choices'),d.get('revision'))
    if action=='backup':return dict(name=backup(db,base,True))
    if action=='restore':return dict(count=restore(db,base,d['name']))
    if action=='folder':
        root.mkdir(parents=True,exist_ok=True);os.startfile(str(root));return {}
    if action in ('refresh','resolve'):
        conflicts=reconcile(db,root,True,d if action=='resolve' else None)
        backup(db,base)
        return dict(conflicts=conflicts)
    if action=='import':
        files=d['files']
        if not 0<len(files)<=300 or sum(len(f['body']) for f in files)>8000000:raise ValueError('每批最多 300 篇，合计 800 万字')
        with db() as c:
            for f in files:
                title=f['title'].strip()[:200] or '未命名'
                nid=c.execute('insert into notes(title,body) values(?,?)',(title,f['body'])).lastrowid
                c.execute('update notebook set folder=? where nid=?',(folder(f.get('folder','')),nid))
        return dict(count=len(files),id=nid)
    with db() as c:
        if action=='list':
            return dict(entries=[dict(r) for r in c.execute('select nid,folder,sync from notebook')],
              trash=[dict(r) for r in c.execute('select id,title,removed from note_trash order by id desc')],
              records=[dict(r) for r in c.execute('select * from captures where archived<>2 order by id desc limit 1000')],
              backups=sorted([x.name for x in (base/'backups').glob('*.zip')],reverse=True),
              prefs=dict(c.execute('select k,v from vault_prefs')))
        if action=='move':
            c.execute('update notebook set folder=?,rev=0 where nid=?',(folder(d['folder']),key))
        elif action=='select':
            c.execute('update notebook set sync=? where nid=?',(int(bool(d['sync'])),key))
        elif action=='undelete':
            t=c.execute('select * from note_trash where id=?',(key,)).fetchone()
            if not t:raise ValueError('已经恢复')
            nid=c.execute('insert into notes(title,body,meeting) values(?,?,(select id from meetings where id=?))',(t['title'],t['body'],t['meeting'])).lastrowid
            c.execute('update notebook set folder=?,uid=? where nid=?',(t['folder'],t['uid'],nid))
            c.execute('delete from note_trash where id=?',(key,))
            return dict(id=nid)
        elif action=='capture':
            text=str(d.get('body','')).strip()
            if not text or len(text)>100000:raise ValueError('请输入 1 至 10 万字')
            return dict(id=c.execute('insert into captures(kind,body,tag,source) values(?,?,?,?)',(d.get('kind','文字')[:16],text,d.get('tag','')[:150],d.get('source','')[:2048])).lastrowid)
        elif action=='archive':
            c.executemany('update captures set archived=? where id=?',[(int(bool(d['archived'])),i) for i in d['ids']])
        elif action=='studio':
            if 'value' in d:
                body=json.dumps(d['value'],ensure_ascii=False,allow_nan=False)
                if len(body)>2000000:raise ValueError('高级画布过大')
                c.execute("begin immediate")
                old=c.execute("select version from studios where nid=?",(key,)).fetchone()
                if (old[0] if old else 0)!=d.get('version'):raise ValueError('画布已在其他窗口修改，请重新打开')
                c.execute("insert into studios(nid,value) values(?,?) on conflict(nid) do update set value=excluded.value,version=version+1",(key,body))
            b=c.execute('select value,version from studios where nid=?',(key,)).fetchone()
            return dict(value=json.loads(b[0]),version=b[1]) if b else dict(value=None,version=0)
        elif action=='board':
            if 'value' in d:
                body=json.dumps(d['value'],ensure_ascii=False)
                if len(body)>2000000:raise ValueError('画布过大')
                cursor=c.execute('''insert into boards(nid,value) values(?,?) on conflict(nid) do update set
                    value=excluded.value,version=version+1 where version=?''',(key,body,d.get('version',0)))
                if not cursor.rowcount:raise ValueError('画布已在其他窗口修改，请重新打开')
            b=c.execute('select value,version from boards where nid=?',(key,)).fetchone()
            return dict(value=json.loads(b[0]),version=b[1]) if b else dict(value=None,version=0)
        elif action=='sources':
            out=[dict(r) for r in c.execute('select m.id,m.title,r.body from meetings m join reports r on r.mid=m.id order by m.created desc limit 120')]
            return out
        else:raise ValueError('无效的工作区操作')
    return {}

def worker(db,base):
    """Flush changed versions outside the meeting loop. Poll metadata, never audio."""
    while True:
        time.sleep(6)
        try:
            with db() as c:
                dirty=c.execute('select 1 from notebook b join notes n on n.id=b.nid where b.rev<>n.version limit 1').fetchone() or c.execute("select 1 from note_trash where file!='' limit 1").fetchone()
            if dirty:reconcile(db,base/'Markdown')
            if not (base/'backups'/datetime.now().strftime('%Y%m%d-auto.zip')).exists() and dirty:backup(db,base)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning('Markdown sync: %s',type(e).__name__)
