import unittest, sqlite3, tempfile, subprocess, shutil, io
from pathlib import Path
from contextlib import contextmanager, closing
from types import SimpleNamespace
import vault, note_git

def make_db(root):
    root.mkdir(parents=True)
    @contextmanager
    def db():
        with closing(sqlite3.connect(root/'test.sqlite')) as c,c:
            c.row_factory=sqlite3.Row
            c.execute('pragma foreign_keys=on')
            yield c
    with db() as c:
        c.executescript("""create table meetings(id text primary key);
        create table notes(id integer primary key,title text,body text,meeting text,version integer default 1,updated text);
        create table note_history(note integer,version integer,title text,body text,updated text,primary key(note,version));""")
        vault.setup(c)
    return db

class Vault(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base=Path(folder.name);self.root=self.base/'a';self.db=make_db(self.root)
        with self.db() as c:
            c.execute("insert into notes(title,body) values('会议记录','第一版')")
    def call(self,act,**d):
        return vault.process(self.db,self.root,dict(action=act,**d))
    def test_conflict(self):
        self.call('refresh')
        path=next((self.root/'Markdown').glob('*.md'))
        path.write_text('外部修改','utf8')
        with self.db() as c:vault.write_note(c,vault.rows(c)[0],'内部修改')
        d=self.call('refresh')['conflicts'][0]
        self.assertEqual(path.read_text('utf8'),'外部修改')
        self.call('resolve',choice='both',**d)
        self.assertEqual(path.read_text('utf8'),'内部修改')
        with self.db() as c:self.assertEqual(len(vault.rows(c)),2)
    def test_delete_restore(self):
        self.call('move',id=1,folder='设计/会议')
        self.call('refresh')
        with self.db() as c:c.execute('delete from notes')
        self.call('refresh')
        self.assertFalse(list((self.root/'Markdown').rglob('*.md')))
        self.call('undelete',id=self.call('list')['trash'][0]['id'])
        self.call('refresh')
        self.assertEqual(next((self.root/'Markdown').rglob('*.md')).read_text('utf8'),'第一版')
    def test_recover(self):
        self.call('capture',kind='链接',body='example')
        name=self.call('backup')['name']
        self.assertEqual(self.call('restore',name=name)['count'],1)
        self.assertEqual(len(self.call('list')['records']),2)
    def test_paths(self):
        for u in ['file:///C:/private','https://user:pass@host/path','-oProxyCommand=bad','http://host/repo']:
            with self.assertRaises(ValueError):note_git.endpoint(u)
        with self.assertRaises(ValueError):vault.safe(self.root,'../outside')
    def test_git(self):
        remote=self.base/'remote.git'
        subprocess.run(['git','init','-q','--bare',str(remote)],check=True)
        b=self.base/'b';other=make_db(b)
        def sync(root,db,choices=None):
            args=db,root,str(remote)
            preview=note_git.exchange(*args,'compare',local_test=True)
            note_git.exchange(*args,'sync',choices,preview['revision'],local_test=True)
        with self.db() as c:
            c.execute('update notebook set sync=1')
            c.execute("insert into notes(title,body) values('私人','私密')")
        sync(self.root,self.db);sync(b,other)
        with other() as c:
            self.assertEqual(len(vault.rows(c)),1)
            r=vault.rows(c)[0];uid=r['uid']
            vault.write_note(c,r,'B 修改')
        with self.db() as c:vault.write_note(c,vault.rows(c)[0],'A 修改')
        sync(self.root,self.db)
        with self.assertRaisesRegex(ValueError,'冲突'):sync(b,other)
        sync(b,other,{uid:'pull'})
        with other() as c:self.assertEqual(vault.rows(c)[0]['body'],'A 修改')
