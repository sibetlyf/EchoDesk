import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import app,minutes,semantics,voice_groups
import numpy as np,soundfile as sf

class Meeting(unittest.TestCase):
 def setUp(self):
    tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
    local=patch.multiple(app,DATA=Path(tmp.name),DB=Path(tmp.name)/'test.db',agent_enabled=False)
    local.start();self.addCleanup(local.stop)
    app.init()
    self.mid='a'*32
    with app.db() as c:
        c.execute("insert into meetings(id,title,status) values(?,'项目会','已整理')",(self.mid,))
    self.client=app.app.test_client()
 def api(self,path,body=None,status=200):
    res=self.client.open('/api/'+path,method='POST' if body else 'GET',json=body,base_url='http://127.0.0.1:'+str(app.PORT),headers={'X-Session':app.TOKEN})
    self.assertEqual(res.status_code,status,res.data[:100])
    return res.get_json()
 def add(self,t,n,who='方圆'):
    return app.add_line(self.mid,'text',n,n+1,t,speaker=who)
 def items(self):
    return self.api('state?id='+self.mid)['items']
 def test_topic(self):
    for n in range(12):self.add('我负责周五提交星河验收报告。',n)
    self.add('我来周五提交星河验收报告！',13)
    self.add('我负责周五提交星河验收报告。',14,'周宁')
    self.add('我负责周五提交蓝鲸验收报告。',15)
    self.add('需要跟进。',16)
    self.add('大家能听到吗？',17)
    self.assertEqual(len(self.items()),3)
 def test_separate_projects(self):
    self.add('我负责提交星河测试报告。',0)
    self.add('我负责周五提交蓝鲸测试报告。',1)
    self.assertEqual(len(self.items()),2)
    self.assertFalse(self.items()[-1]['due'])
 def test_risk(self):
    for i in range(10):self.add('支付接口故障。',i)
    self.add('支付接口故障已解决。',11)
    risk=[x for x in self.items() if x['kind']=='风险与未决']
    self.assertEqual(len(risk),1)
    self.assertEqual(risk[0]['state'],'已完成')
    self.assertFalse(risk[0]['focus'])
    self.add('支付接口故障。',12)
    self.assertEqual(sum(r['focus'] for r in self.items()),1)
 def test_latest_metric(self):
    self.add('星河预算为20万元。',1)
    self.add('星河预算调整为32万元。',9)
    self.add('星河预算为25万元。',5)
    self.add('蓝鲸预算为55万元。',10)
    self.assertEqual({i['text'] for i in self.items() if i['focus']},{'星河预算调整为32万元。','蓝鲸预算为55万元。'})
 def test_limits(self):
    for i in range(18):
        self.add(f'我负责周五提交第{i}版文档。',2*i)
        self.add(f'第{i}号接口故障。',2*i+1)
    items=self.items()
    self.assertEqual(len(items),36)
    self.assertEqual(sum(r['focus'] for r in items),8)
    with app.db() as c:
        lines=app.rows(c,'select * from lines order by start')
        body,stats=minutes.assemble(c,self.mid,lines,dict(format='standard'),'',[])
    self.assertEqual(stats['shownTasks'],5)
    self.assertIn('另有 13 条',body)
    self.assertEqual(body.split('## 风险与未决')[-1].count('- ['),3)
 def test_semantic_duplicate(self):
    t='我负责周五提交月度报表。'
    a=self.add(t,0)
    b=self.add('安排如下。',1)
    with app.db() as c:
        c.execute('update lines set text=? where id=?',(t,b))
        semantics.apply(c,self.mid,{b:t},json.dumps(dict(facts=[dict(kind='待办',id=b,quote=t,owner='方圆',due='周五')])))
    self.assertEqual(len(self.items()),1)
 def test_group(self):
    import speech
    root=Path(__file__).resolve().parents[1]/'meeting-ref/openasr/fixtures'
    a=speech.mono(*sf.read(root/'zh_sample.wav',dtype='float32'))[:80000]
    path=app.audio_path(self.mid,'file')
    sf.write(path,np.concatenate([a,a,a]),16000)
    for i in range(3):app.add_line(self.mid,'file',i*80000,(i+1)*80000,'录音片段',speaker='发言人 '+str(i%2))
    endpoint='speaker-groups/'+self.mid
    groups=self.api(endpoint)['groups']
    self.assertEqual([len(g['clips']) for g in groups],[2,1])
    req=dict(op='save',group=groups[0]['id'],indices=[0,1],name='测试甲')
    self.api(endpoint,req,400)
    result=self.api(endpoint,dict(req,consent=True))
    self.assertEqual(result['count'],2)
    self.assertEqual(self.api('state')['voices'][0]['name'],'测试甲')
    self.api(endpoint,dict(req,consent=True),400)
    with app.db() as c:c.execute("update lines set speaker='发言人 5'")
    self.api(endpoint,dict(req,consent=True),400)
 def test_file_labels(self):
    path=app.audio_path(self.mid,'file')
    sf.write(path,np.zeros(160000),16000)
    rows=[dict(track='file',speaker='未识别',cluster='0',text='云端片段',start=i*48000,stop=i*48000+48000,overlap=i==1) for i in range(3)]
    with app.db() as c:
        c.execute("insert into rereads(mid,phase,proposal) values(?,'待核对',?)",(self.mid,json.dumps(rows)))
    groups=self.api('speaker-groups/'+self.mid)['groups']
    self.assertEqual(groups[0]['label'],'编号 0')
    self.assertEqual(len(groups[0]['clips']),2)
 def test_mixed(self):
    with patch('voice_groups.read',return_value=np.ones(40000)),patch('speech.attributed_turns',return_value=[(0,None,False)]),patch('speech.voiceprint',side_effect=np.eye(2)):
        with self.assertRaisesRegex(ValueError,'不一致'):voice_groups.extract('',[{},{}],.52)
