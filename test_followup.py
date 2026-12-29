import tempfile,unittest,json
from unittest.mock import patch
from pathlib import Path
import app,radar,followup,minutes,engine,surfaces

class Follow(unittest.TestCase):
 def setUp(self):
    temp=tempfile.TemporaryDirectory()
    self.addCleanup(temp.cleanup)
    p=patch.multiple(app,DATA=Path(temp.name),DB=Path(temp.name)/'test.db')
    p.start();self.addCleanup(p.stop)
    app.init()
    self.client=app.app.test_client()
    with app.db() as c:
        c.execute("insert into meetings(id,title,status) values('past','上周','已整理'),('m','本周','录制中')")
        c.execute("insert into preferences(id,settings) values(1,?)",(json.dumps(dict(provider='rules')),))
        self.source=app.add_line('past','text',0,16000,'我负责周五提交星河测试报告。',speaker='陈可',connection=c)
        self.key=c.execute("select id from items where kind='待办'").fetchone()[0]
        c.execute("update items set state='已确认' where id=?",(self.key,))
 def add(self,text,at,who='陈可'):
    return app.add_line('m','system',at*16000,(at+1)*16000,text,speaker=who)
 def request(self,key,data=None):
    response=self.client.open('/api/'+key,method='GET' if data is None else 'POST',json=data,
        base_url=f'http://127.0.0.1:{app.PORT}',headers={'X-Session':app.TOKEN})
    self.assertEqual(response.status_code,200,response.data[:100])
    return response.json
 def state(self):return self.request('state?id=m')
 def proposal(self):
    self.add('星河测试报告改由周宁负责，截止日期改到下周三。',20)
    return next(x for x in self.state()['signals'] if x['kind']=='任务调整')
 def test_split_progress(self):
    self.add('上次的星河测试报告。',1)
    self.add('目前进度百分之七十。',3)
    self.assertTrue(any(x['kind']=='任务进度' and x['target']==self.key for x in self.state()['signals']))
 def test_split_does_not_cross_speakers(self):
    self.add('星河测试报告。',1)
    self.add('目前进度百分之七十。',3,'张扬')
    self.assertFalse(any(x['kind']=='任务进度' for x in self.state()['signals']))
 def test_handoff(self):
    p=self.add('星河测试报告目前进度百分之七十。',3)
    self.add('星河测试报告进度为百分之三十。',1)
    card=self.proposal()
    self.assertEqual(card['target'],self.key)
    self.assertEqual(card['new_due'],'下周三')
    self.assertEqual(card['new_owner'],'周宁')
    self.assertEqual(self.request('signals/'+str(card['id']))['old_owner'],'陈可')
    self.assertEqual(self.state()['items'][-1]['progress'],'70%')
    self.request('signals/'+str(card['id']),dict(op='applyTask'))
    self.add('星河测试报告进度达到90%。',30,'周宁')
    tasks=[x for x in self.state()['items'] if x['kind']=='待办']
    self.assertEqual(len(tasks),1)
    row=tasks[0]
    self.assertEqual((row['owner'],row['due'],row['progress'],row['state']),('周宁','下周三','90%','已确认'))
    timeline=self.request(f'item/{self.key}/history')
    self.assertEqual([x['kind'] for x in timeline['events']],['原始任务','任务进度','任务进度','已调整任务','任务进度'])
    with app.db() as c:
        cfg=dict(format='custom',template="## 任务\n| 负责人 | 截止 | 状态 | 进度 | 调整 | 依据 |")
        body,a=minutes.assemble(c,'m',app.rows(c,"select * from lines where m='m'"),cfg,'',[])
        self.assertIn('周宁 | 下周三 | 已确认 | 90% | 陈可 · 周五 → 周宁 · 下周三',body)
        self.assertIn('['+str(p)+']',body)
        self.assertEqual(a['taskCount'],1)
        self.assertEqual(a['progressCount'],1)
        with self.assertRaises(ValueError):followup.apply(c,card,{})
    tree=surfaces.build(app.db,'m','')
    self.assertIn('进度 · 90%',str(tree['packets']))
 def test_old_record_and_index(self):
    with app.db() as c:
        c.executemany("insert into items(line,kind,text) values(?,'待办',?)",[(self.source,'后续普通工作第'+str(i)+'项') for i in range(900)])
    self.add('星河测试报告已完成百分之八十。',2)
    self.assertEqual(self.state()['signals'][0]['target'],self.key)
    with app.db() as c:
        c.execute("update items set state='已完成' where id=?",(self.key,))
        c.execute("insert into task_search(task_search,rank) values('integrity-check',1)")
        self.assertFalse(c.execute("select 1 from task_search where task_search match '星河测试'").fetchall())
        c.execute("delete from meetings where id='past'")
        c.execute("insert into task_search(task_search,rank) values('integrity-check',1)")
    self.assertEqual(self.state()['signals'][0]['kind'],'进度待关联')
 def test_ambiguous(self):
    app.add_line('past','text',2,3,'我负责提交星河测试报告。',speaker='陈可')
    self.add('星河测试报告进度为90%。',3)
    self.assertIsNone(self.state()['signals'][0]['target'])
    change=self.proposal()
    self.assertIsNone(change['target'])
    self.request('signals/'+str(change['id']),dict(op='applyTask',target=self.key,before=['我负责周五提交星河测试报告。','陈可','周五','已确认']))
    self.assertEqual(self.request(f'item/{self.key}/history')['item']['owner'],'周宁')
 def test_different_project(self):
    self.add('蓝鲸测试报告进度完成70%。',1)
    self.assertIsNone(self.state()['signals'][0]['target'])

 def test_rule_edit_during_probe(self):
    from unittest.mock import Mock
    import callwatch
    begin=Mock(return_value='m')
    sup=callwatch.Supervisor(app.db,begin,Mock(),lambda:None)
    sup.set_rule(dict(key='wemeet',mode='auto',consent=True,tracks={'system':1}))
    self.assertTrue(sup.rescan.is_set())
    sup.apply('wemeet','腾讯会议','auto','live',1,90,{'system':1})
    def change(handles):
        sup.set_rule(dict(key='wemeet',mode='off'))
        return 'live'
    with patch.object(callwatch,'desktop',return_value={'wemeet':dict(windows=[(123,'Test','test')])}),patch.object(callwatch,'ui_probe',side_effect=change):
        sup.scan()
    begin.assert_not_called()
    self.assertNotIn('wemeet',sup.states)
    self.assertEqual(sup.config()[0]['wemeet']['mode'],'off')

 def test_negative(self):
    for i,x in enumerate(['星河测试报告不要改由周宁负责。','星河测试报告是否改由周宁负责？','星河测试报告可能改由周宁负责。','星河测试报告改由周宁负责还是陈可负责？']):
        self.add(x,i)
    self.assertFalse([r for r in self.state()['signals'] if r['kind']=='任务调整'])
 def test_stale(self):
    card=self.proposal()
    with app.db() as c:
        c.execute("update items set owner='人工更正' where id=?",(self.key,))
        with self.assertRaisesRegex(ValueError,'已更新'):followup.apply(c,card,{})
 def test_deadline(self):
    self.add('星河测试报告改到下周三提交。',1)
    state=self.state()
    self.assertEqual(len([i for i in state['items'] if i['kind']=='待办']),1)
    card=next(s for s in state['signals'] if s['kind']=='任务调整')
    self.assertEqual(card['new_due'],'下周三')
    self.assertEqual(card['target'],self.key)
    with app.db() as c:
        c.execute('update preferences set settings=?',(json.dumps(dict(recall=False)),))
        with self.assertRaisesRegex(ValueError,'关闭'):followup.apply(c,card,{})

 def test_policy(self):
    with app.db() as c:c.execute('update preferences set settings=?',(json.dumps(dict(recall=False)),))
    self.add('星河测试报告进度达到60%。',5)
    self.assertIsNone(self.state()['signals'][0]['target'])
 def test_tour(self):
    self.assertTrue(self.state()['welcome'])
    before=self.state()['cursor']
    sample=self.request('tour')
    self.assertIn('70%',sample['body'])
    self.assertEqual(self.state()['cursor'],before)
    self.request('tour',{})
    app.init()
    self.assertFalse(self.state()['welcome'])
 def test_highlights(self):
    rows=[dict(id=100+i,text='发言'+str(i),speaker='测试',start=i) for i in range(90)]
    with app.db() as c:
        text,a=minutes.assemble(c,'m',rows,dict(format='standard'),'[189][105][104]',[])
        self.assertIn('[189]',text)
        self.assertIn('[105]',text)
        self.assertIn('[145]',text)
        self.assertEqual(len(a['quoted']),10)

 def test_report_at_handoff(self):
    card=self.proposal()
    self.request('signals/'+str(card['id']),dict(op='applyTask'))
    with app.db() as c:
        old=minutes.assignments(c,'past')[0]
        self.assertEqual((old['owner'],old['due']),('陈可','周五'))
        current=minutes.assignments(c,'m')[0]
        self.assertEqual((current['owner'],current['due']),('周宁','下周三'))
        self.assertEqual(c.execute('select owner from items where id=?',(self.key,)).fetchone()[0],'周宁')
 def test_progress_template_aliases_and_alignment(self):
    a=self.add('星河测试报告目前进度百分之七十。',3)
    b=self.add('星河测试报告进度达到90%。',6)
    with app.db() as c:
        cfg=dict(format='custom',template='## 项目进度\n工作项 | 经办人 | 完成率 | 完成时间 | 引用\n:--- | --- | ---: | --- | ---')
        body,audit=minutes.assemble(c,'m',app.rows(c,"select * from lines where m='m'"),cfg,'',[])
        self.assertIn('| :--- | --- | ---: | --- | --- |',body)
        self.assertIn(f'陈可 | 70% | 周五 | [{a}]',body)
        self.assertIn(f'陈可 | 90% | 周五 | [{b}]',body)
        self.assertEqual(audit['quoted'],[a,b])
        cfg['recall']=False
        body,_=minutes.assemble(c,'m',app.rows(c,"select * from lines where m='m'"),cfg,'',[])
        self.assertNotIn('周五',body)
 def test_invalid_layout_at_configuration(self):
    for table in ('| 任务 | | 负责人 |','任务 | 经办人\n---|---|---'):
        with self.assertRaises(ValueError):minutes.headings(dict(format='custom',template='## 任务\n'+table))

 def test_progress_before_and_after_transfer(self):
    a=self.add('星河测试报告目前进度百分之七十。',3)
    card=self.proposal()
    self.request('signals/'+str(card['id']),dict(op='applyTask'))
    b=self.add('星河测试报告进度达到90%。',30,'周宁')
    self.add('预计完成率达到100%。',40)
    self.add('参考之前的《星河验收方案》。',43)
    with app.db() as c:
        cfg=dict(format='custom',template="## 任务进度\n| 负责人 | 期限 | 完成率 | 依据 |")
        body,audit=minutes.assemble(c,'m',app.rows(c,"select * from lines where m='m'"),cfg,f'[{b}]',[])
        self.assertEqual(body.splitlines()[-2:],[f'| 陈可 | 周五 | 70% | [{a}] |',f'| 周宁 | 下周三 | 90% | [{b}] |'])
        self.assertEqual(audit['quoted'],[a,b])
