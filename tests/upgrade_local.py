"""Check in-place data migration with two extracted installers and isolated fixture data."""
from pathlib import Path
from contextlib import contextmanager
import tempfile,subprocess,os,sys,requests,time,re,socket,sqlite3
from contextlib import closing
root=Path(__file__).resolve().parents[1]

@contextmanager
def run(binary,data,models=None):
    with socket.socket() as socket_:
        socket_.bind(('127.0.0.1',0))
        port=socket_.getsockname()[1]
    base='http://127.0.0.1:'+str(port)
    command=[str(Path(binary).resolve())] if binary else [sys.executable,'app.py']
    proc=subprocess.Popen([*command,'--headless'],cwd=root,env=dict(os.environ,
        MEETING_PORT=str(port),MEETING_DATA=data,ECHO_MODEL_DIR=str(models or Path(data)/'empty')),
        creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(120):
            try:
                if proc.poll() is not None:raise RuntimeError('premature exit')
                token=re.search('name="session" content="([^"]+)"',requests.get(base,timeout=1).text)[1]
                break
            except (requests.ConnectionError,requests.Timeout):time.sleep(.15)
        else:raise RuntimeError('startup failed')
        def api(path,body=None):
            r=requests.request('POST' if body is not None else 'GET',base+'/api/'+path,json=body,
                    headers={'X-Session':token},timeout=12)
            assert r.ok,r.text[:200]
            return r.json()
        api.pid=proc.pid
        api.base=base
        yield api
    finally:
        proc.terminate()
        proc.wait(timeout=12)
        time.sleep(.5)

if __name__=='__main__':
  with tempfile.TemporaryDirectory() as folder:
    old,new=sys.argv[1:3]
    q='北斗增压阀'
    body='长笔记正文\n'*2500+q+'的验收标准是气压稳定。'
    with run(old,folder) as api:
        # A fresh installation with the tour records dismissal only on explicit skip/finish.
        # Pre-tour versions instead infer it on upgrade from existing meetings.
        if api('state').get('welcome'):
            api('tour',{})
            assert not api('state')['welcome']
        a=api('notes',dict(title='设计附件',body=body))
        b=api('notes',dict(title='个人记录',body=q))
        api('knowledge',dict(id=a['id'],share=True))
        assert api('state')['shared']==[a['id']]
        api('settings/save',dict(provider='rules',archive=False))
        mid=api('join',dict(title='工程周会',url=''))['id']
        api('room/'+mid+'/line',dict(text='陈可：我负责周五提交北斗校准报告。'))
        key=next(x['id'] for x in api('state')['items'] if x['kind']=='待办')
        api('meeting/'+mid+'/stop',{})
        for attempt in range(40):
            if any(x['phase']=='已整理' for x in api('state')['reports']):break
            time.sleep(.1)
        else:raise AssertionError('old meeting failed to archive')
    with run(new,folder) as api:
        assert not api('state')['welcome']
        current=api('join',dict(title='工程周会跟进',url=''))['id']
        api('room/'+current+'/line',dict(text='陈可：北斗校准报告进度已完成80%。'))
        task=next(i for i in api('state')['items'] if i['id']==key)
        assert task['progress']=='80%',task
        assert len(api('item/'+str(key)+'/history')['events'])==2
        assert api('state')['shared']==[a['id']]
        results=api('knowledge?q='+q)['items']
        assert len(results)==1 and results[0]['id']==a['id'] and '气压稳定' in results[0]['excerpt']
        api('notes',dict(a,body='更新后的验收标准'))
        assert not api('knowledge?q='+q)['items']
        assert len(api('knowledge?q=验收标准')['items'])==1
    with run(new,folder) as api:
        assert len(api('state')['notes'])==2
        assert len(api('knowledge?q=验收标准')['items'])==1
        api('knowledge',dict(id=a['id'],share=False))
        assert not api('knowledge')['items']
    with closing(sqlite3.connect(str(Path(folder)/'meetings.sqlite'))) as c:
        assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
        assert not c.execute('pragma foreign_key_check').fetchall()
        c.execute("insert into task_search(task_search,rank) values('integrity-check',1)")
        c.execute("insert into published_search(published_search,rank) values('integrity-check',1)")
    print('MIGRATION PASS old database, private exclusion, long note edit, restart, revoke, integrity')
