import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch,Mock
import numpy as np
import app, providers, engine, semantics, speech


class Routing(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        roots=patch.multiple(app,DATA=Path(tmp.name),DB=Path(tmp.name)/'meet.db')
        roots.start()
        self.addCleanup(roots.stop)
        app.init()
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('x','核对','录制中')")
            engine.configure(c,dict(provider='compatible',endpoint='http://localhost:8901/v1',
                                    key='secret',semantic=True,model='model'),True)
            self.cfg=app.agent.config(c)
        self.addCleanup(setattr,engine,'_failure',None)

    def test_presets(self):
        with app.db() as c:
            for provider in providers.CLOUD:
                with self.assertRaises(ValueError):
                    engine.configure(c,dict(provider=provider,key='k'),False)
                cfg=engine.configure(c,dict(provider=provider,key='k',allowRemote=True),False)
                self.assertEqual(cfg['protocol'],providers.protocol(provider))
                self.assertFalse(cfg['semantic'])
            cfg=engine.configure(c,dict(endpoint='http://localhost:8902/v1'),False)
            self.assertFalse(cfg.get('_key'))
        with self.assertRaises(ValueError):
            providers.endpoint('https://example.com/v1/messages','chat')

    def test_transport(self):
        outputs={'anthropic':{'content':[{'type':'thinking','text':'bad'},{'type':'text','text':'OK'}]},
                 'responses':{'output':[{'type':'reasoning'},{'type':'message','content':[{'type':'output_text','text':'OK'}]}]},
                 'chat':{'choices':[{'message':{'content':'OK'}}]}}
        for mode,path in providers.PATHS.items():
            cfg=dict(self.cfg,protocol=mode,endpoint=self.cfg['endpoint']+path)
            with patch('requests.post',return_value=Mock(status_code=200,json=lambda:outputs[mode])) as post:
                self.assertEqual(engine.chat(cfg,'sys','ask',strict=True),'OK')
                self.assertEqual(post.call_args.args[0],cfg['endpoint'])
                kw=post.call_args.kwargs
                self.assertFalse(kw['allow_redirects'])
                self.assertEqual('x-api-key' in kw['headers'],mode=='anthropic')
                self.assertEqual('Authorization' in kw['headers'],mode!='anthropic')
                self.assertNotIn('secret',str(kw['json']))

    def test_fallback(self):
        with patch('requests.post',return_value=Mock(status_code=503)) as post,patch.object(engine,'OLLAMA',None):
            for _ in range(2):
                self.assertEqual(engine.chat(self.cfg,'sys','q'),'')
            self.assertEqual(post.call_count,1)
            with self.assertRaisesRegex(ValueError,'503'):
                engine.chat(self.cfg,'sys','q',strict=True)
            self.assertIn('503',engine.transport_status(self.cfg))

    def test_fallback_qwen(self):
        with patch.object(engine,'OLLAMA','test'),patch.object(Path,'is_file',return_value=True),patch.object(engine,'start_model'),patch(
            'requests.post',side_effect=[Mock(status_code=429),Mock(status_code=200,json=lambda:{'message':{'content':'local'}})]) as post:
            self.assertEqual(engine.chat(self.cfg,'sys','q'),'local')
            self.assertEqual(post.call_args.args[0],engine.BUNDLED+'/api/chat')
            self.assertNotIn('secret',str(post.call_args))

    def test_evidence(self):
        quote='图纸这块就包在小周身上。'
        key=app.add_line('x','text',1,2,quote,speaker='周')
        k=app.add_line('x','text',2,3,'不要让小周跑一趟。',speaker='陈')
        fact=dict(id=key,quote=quote,kind='待办',owner='小周',due='明年')
        raw=json.dumps(dict(facts=[fact,fact,dict(fact,id=k,quote='小周跑一趟'),dict(fact,quote='虚构发言'),dict(fact,kind='日程')]))
        with patch.object(engine,'chat',return_value=raw):
            semantics.flush(app.agent,'x',self.cfg)
        with app.db() as c:
            rows=c.execute("select owner,due,state from items where kind='待办'").fetchall()
            self.assertEqual(list(map(tuple,rows)),[('小周','','待核对')])
            self.assertEqual(c.execute('select count(*) from calendar').fetchone()[0],0)
            self.assertEqual(c.execute("select count(*) from signal_cards where kind='日程建议'").fetchone()[0],1)

    def test_late_response(self):
        for action in ('edit','pause','switch'):
            quote='包在小周身上'
            key=app.add_line('x','text',1,2,quote,speaker='周')
            def delayed(*args,**kwargs):
                with app.db() as c:
                    if action=='edit':c.execute("update lines set text='改了' where id=?",(key,))
                    if action=='pause':c.execute("insert into agent_pauses values('x')")
                    if action=='switch':engine.configure(c,dict(provider='rules'),True)
                return json.dumps(dict(facts=[dict(id=key,kind='待办',quote=quote)]))
            with patch.object(engine,'chat',side_effect=delayed) as run:
                semantics.batch(app.agent)
                self.assertTrue(run.called)
            with app.db() as c:
                self.assertFalse(c.execute("select 1 from items where kind='待办'").fetchone())
                c.execute("delete from agent_pauses")

    def test_question_never_speaks(self):
        quote='想听听大家对图纸的意见'
        key=app.add_line('x','text',1,2,quote,speaker='周')
        with app.db() as c:
            raw=json.dumps(dict(facts=[dict(id=key,kind='提问',quote=quote)]))
            semantics.apply(c,'x',{key:quote},raw)
            self.assertEqual(c.execute('select phase from live_jobs where line=?',(key,)).fetchone()[0],'草稿')

    def test_normalized_voice(self):
        samples=[dict(name='bad',vector=b'0'),dict(name='Alice',vector=np.array([.03,0],'f').tobytes())]
        self.assertEqual(speech.identify(np.array([1.,0]),samples)[0],'Alice')
        samples.append(dict(name='Bob',vector=np.array([12.,.1],'f').tobytes()))
        self.assertIsNone(speech.identify(np.array([1.,0]),samples)[0])
