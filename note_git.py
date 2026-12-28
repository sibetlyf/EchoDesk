"""Opt-in note exchange on a dedicated Git branch. Never checks out remote files."""
import json, os, re, subprocess, shutil
from urllib.parse import urlsplit
from vault import sha, safe, atomic, rows, write_note, folder, lock, backup
from pathlib import Path

BRANCH='refs/heads/echodesk-notes'
ASSET=r'assets/([0-9a-f]{64}\.[a-z0-9]{2,6})'
NOTE=r'notes/([a-f0-9]{32})\.md'
def endpoint(url):
    p=urlsplit(url)
    if (p.scheme!='https' or not p.hostname or p.username or p.password or p.query or p.fragment
        or not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]+)?/[\w./-]+',url)
        or '..' in url):raise ValueError('请填写不含凭据的 HTTPS Git 仓库地址')
    return url

def encode(r):
    return ('<!-- EchoDesk '+json.dumps([r['title'],r['folder']],ensure_ascii=False)+' -->\n'+r['body']).encode()

def decode(data):
    h,sep,body=data.decode('utf8').partition('\n')
    if not sep or not h.startswith('<!-- EchoDesk ') or not h.endswith(' -->') or len(body)>4000000:raise ValueError('远端笔记格式无效')
    title,group=json.loads(h[14:-4])
    if not isinstance(title,str) or not isinstance(group,str):raise ValueError('远端笔记信息无效')
    return title,folder(group),body

def exchange(db,base,url,action,choices=None,expected=None,*,local_test=False):
    if not local_test:endpoint(url)
    if not shutil.which('git'):raise ValueError('请先安装 Git for Windows，并用 Git 凭据管理器登录目标平台。')
    fingerprint=sha(url.encode()); repo=base/'git'/fingerprint
    repo.mkdir(parents=True,exist_ok=True)
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='never',GIT_ALLOW_PROTOCOL='file' if local_test else 'https')
    def git(*args,data=None):
        try:
            p=subprocess.run(['git','-c','user.name=EchoDesk','-c','user.email=notes@echodesk.invalid','-c','http.sslVerify=true',
                '-c','core.hooksPath='+str(repo/'disabled-hooks'),*args],cwd=repo,env=env,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                timeout=65,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired:raise ValueError('Git 超时，请检查网络并重新比较')
        if p.returncode:raise ValueError('Git 操作失败，请检查网络、仓库权限和凭据，重新比较后再同步。')
        return p.stdout
    with lock:
        if not (repo/'HEAD').exists():git('init','--bare','--quiet')
        tip=git('ls-remote',url,BRANCH).split()
        if tip:
            git('fetch','--no-tags','--depth=1',url,BRANCH)
            head=git('rev-parse','FETCH_HEAD').strip().decode()
            git('read-tree',head)
        else:
            head=''
            git('read-tree','--empty')
        with db() as c:
            docs={x['uid']:x for x in rows(c)}
            before=dict(c.execute('select uid,sha from sync_base where remote=?',(fingerprint,)))
        remote={}
        if head:
            for item in git('ls-tree','-r','-z','--name-only',head,'notes').split(b'\0'):
                if not item:continue
                m=re.fullmatch(NOTE,item.decode())
                if not m:continue
                loc=head+':'+item.decode()
                if int(git('cat-file','-s',loc))>16004000:raise ValueError('远程文稿过大')
                remote[m[1]]=git('show',loc)
        plan=[];digests={};publish={};pull={};choices=choices or {}
        local={k:encode(v) for k,v in docs.items() if v['sync']}
        revision=sha(json.dumps([head,{k:sha(x) for k,x in local.items()}],sort_keys=True).encode())
        if action=='sync' and revision!=expected:raise ValueError('本机或远端已改变，请先重新比较')
        for k in sorted(set(remote)|set(local)):
            if k in docs and not docs[k]['sync']:continue
            a=local.get(k);b=remote.get(k);prior=before.get(k)
            x=sha(a) if a is not None else None;y=sha(b) if b is not None else None
            if x==y:digests[k]=x;continue
            if a is None and prior:continue
            if b is None and prior:mode='conflict'
            elif a is None or x==prior:mode='pull'
            elif b is None or y==prior:mode='push'
            else:mode='conflict'
            label=docs[k]['title'] if k in docs else decode(b)[0]
            if mode=='conflict' and choices.get(k) in ('push','pull'):mode=choices[k]
            plan.append(dict(uid=k,title=label,mode=mode,local=docs[k]['body'][:900] if a else '',remote=decode(b)[2][:900] if b else '',absent=b is None))
            if mode=='push':publish['notes/'+k+'.md']=a;digests[k]=x
            elif mode=='pull' and b is not None:pull[k]=decode(b);digests[k]=y
        if action=='compare':return dict(plan=plan,revision=revision)
        if action!='sync' or any(v['mode']=='conflict' or v['absent'] and v['mode']=='pull' for v in plan):
            raise ValueError('请先解决版本冲突')
        backup(db,base,True)
        for doc in list(publish.values()):
            for name in set(re.findall(ASSET,doc.decode())):
                key='assets/'+name
                f=safe(base,key)
                if f.is_file() and sha(f.read_bytes())==f.stem:publish[key]=f.read_bytes()
        for title,group,body in pull.values():
            for name in set(re.findall(ASSET,body)):
                key='assets/'+name;f=safe(base,key)
                if f.exists():continue
                loc=head+':'+key
                if int(git('cat-file','-s',loc))>24*1024**2:raise ValueError('远程附件过大')
                blob=git('show',loc)
                if sha(blob)!=f.stem:raise ValueError('附件校验失败')
                atomic(f,blob)
        for name,raw in publish.items():
            obj=git('hash-object','-w','--stdin',data=raw).strip().decode()
            git('update-index','--add','--cacheinfo','100644',obj,name)
        if publish:
            tree=git('write-tree').strip().decode()
            commit=git('commit-tree',tree,*(['-p',head] if head else []),'-m','Sync selected EchoDesk notes').strip().decode()
            git('push',url,commit+':'+BRANCH)
        with db() as c:
            for k,(title,group,body) in pull.items():
                if k in docs:write_note(c,docs[k],body,title)
                else:
                    nid=c.execute('insert into notes(title,body) values(?,?)',(title,body)).lastrowid
                    c.execute('update notebook set uid=?,sync=1 where nid=?',(k,nid))
                c.execute('update notebook set folder=?,rev=0 where uid=?',(group,k))
            c.executemany('insert or replace into sync_base values(?,?,?)',[(fingerprint,k,v) for k,v in digests.items()])
            c.execute("insert or replace into vault_prefs values('remote',?)",(url,))
        return dict(sent=sum(k.startswith('notes/') for k in publish),received=len(pull))
