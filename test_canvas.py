import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
import app,engine,surfaces

class Canvas(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        p=patch.multiple(app,DATA=Path(t.name),DB=Path(t.name)/'meeting.sqlite')
        p.start();self.addCleanup(p.stop)
        app.init()
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('m','周会','录制中')")
            engine.configure(c,dict(provider='compatible',endpoint='http://localhost:8989',model='isolated'),True)
        self.k=app.add_line('m','system',0,16000,'我们已经完成回归测试。')
    def plan(self,*args):
        app.add_line('m','system',16000,32000,'补充另一项讨论。')
        return json.dumps(dict(type='Column',children=[self.k,dict(type='TextField',title='备注'),
            dict(type='ChoicePicker',title='结果',options=['同意','拒绝']),dict(type='DateTimeInput',title='日期')]))
    def generate(self):
        with patch('engine.chat',side_effect=self.plan):
            self.d=surfaces.build(app.db,'m','开会')
        self.assertEqual(self.d['added'],1)
        fields=[x['value']['@path'].split('/')[-1] for x in self.d['packets'][1]['updateComponents']['components']
                  if x.get('value',{}).get('@path','').startswith('/fields/')]
        self.text,self.pick,self.date=fields
    def apply(self,**kw):
        with app.db() as c:
            return surfaces.apply(c,dict(surface=self.d['surface'],**kw))
    def save(self,text='提交'):
        return self.apply(intent='collect',values={self.text:text,self.pick:['同意'],self.date:'2027-03-20'})
    def test_save(self):
        self.generate()
        app.add_line('m','system',32000,48000,'没有其他内容。')
        self.apply(intent='star',line=self.k)
        self.save();self.save();self.save('修改')
        with app.db() as c:
            (note,)=c.execute('select * from notes').fetchall()
            self.assertEqual(note['version'],2)
            self.assertIn('修改',note['body'])
            c.execute('update notes set version=3,body="我的修改"')
        with self.assertRaises(ValueError):self.save()
    def test_edit(self):
        self.generate()
        with app.db() as c:c.execute('update lines set speaker="其他人" where id=?',(self.k,))
        with self.assertRaises(ValueError):self.save()
        with self.assertRaises(ValueError):self.apply(intent='note',line=self.k)
    def test_shared(self):
        self.generate();self.save()
        with app.db() as c:c.execute("insert into library(nid,kind) select id,'manual' from notes")
        with self.assertRaises(ValueError):self.save('私人补充')
        with app.db() as c:c.execute('delete from notes')
        with self.assertRaises(ValueError):self.save()
    def test_values(self):
        self.generate()
        for values in ({'fake':1},{self.pick:['x']},{self.date:'2027-02-29'},{self.text:10},{self.pick:['同意','拒绝']}):
            with self.assertRaises(ValueError):self.apply(intent='collect',values=values)
        with app.db() as c:self.assertFalse(c.execute('select * from notes').fetchall())
