"""Check in-place data migration with two extracted installers and isolated fixture data."""
from pathlib import Path
from contextlib import contextmanager
import tempfile,subprocess,os,sys,requests,time,re,socket,sqlite3
from contextlib import closing
root=Path(__file__).resolve().parents[1]

@contextmanager
def run(binary,data):
    with socket.socket() as socket_:
        socket_.bind(('127.0.0.1',0))
        port=socket_.getsockname()[1]
    base='http://127.0.0.1:'+str(port)
    proc=subprocess.Popen([str(Path(binary).resolve()),'--headless'],cwd=root,env=dict(os.environ,
        MEETING_PORT=str(port),MEETING_DATA=data,ECHO_MODEL_DIR=str(Path(data)/'empty')),
        creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(120):
            try:
                if proc.poll() is not None:raise RuntimeError('premature exit')
                token=re.search('name="session" content="([^"]+)"',requests.get(base,timeout=1).text)[1]
                break
            except requests.ConnectionError:time.sleep(.15)
        else:raise RuntimeError('startup failed')
        def api(path,body=None):
            r=requests.request('POST' if body is not None else 'GET',base+'/api/'+path,json=body,
                    headers={'X-Session':token},timeout=12)
            assert r.ok,r.text[:200]
            return r.json()
        yield api
    finally:
        proc.terminate()
        proc.wait(timeout=12)
        time.sleep(.5)

with tempfile.TemporaryDirectory() as folder:
    old,new=sys.argv[1:3]
    q='北斗增压阀'
    body='长笔记正文\n'*2500+q+'的验收标准是气压稳定。'
    with run(old,folder) as api:
        a=api('notes',dict(title='设计附件',body=body))
        b=api('notes',dict(title='个人记录',body=q))
        api('knowledge',dict(id=a['id'],share=True))
        assert api('state')['shared']==[a['id']]
    with run(new,folder) as api:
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
        c.execute("insert into published_search(published_search,rank) values('integrity-check',1)")
    print('MIGRATION PASS old database, private exclusion, long note edit, restart, revoke, integrity')
