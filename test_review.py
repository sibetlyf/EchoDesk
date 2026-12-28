import tempfile,unittest,time,json
from pathlib import Path
from unittest.mock import patch
import numpy as np
import app,speech,review,engine
import soundfile as sf
ROOT=Path(__file__).resolve().parents[1]/'meeting-ref/openasr/fixtures'
def sample(name):return speech.mono(*sf.read(ROOT/name,dtype='float32'))

class SecondPass(unittest.TestCase):
 def setUp(self):
    tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
    local=patch.multiple(app,DATA=Path(tmp.name),DB=Path(tmp.name)/'test.db',agent_enabled=False)
    local.start();self.addCleanup(local.stop)
    app.init()
    self.mid='b'*32
    with app.db() as c:c.execute("insert into meetings(id,title,status) values(?,'交付评审','已整理')",(self.mid,))
 def wait(self):
    for _ in range(240):
        with app.db() as c:
            if c.execute('select status from meetings').fetchone()[0]=='已整理':
                record=dict(c.execute('select * from rereads').fetchone())
                print('review',record['phase'],record['detail'],flush=True)
                return record
        time.sleep(.15)
    self.fail('second pass timeout')
 def line(self,text):
    return app.add_line(self.mid,'system',0,80000,text,speaker='发言人 1')
 def test_guard(self):
    self.line('我负责周五提交测试清单。')
    with app.db() as c:
        original=app.rows(c,'select * from lines')
        proposal=[dict(original[0],text='我负责周四提交测试清单。',evidence='')]
        self.assertFalse(review.reconcile(c,self.mid,original,proposal,app.add_line)[0])
        c.execute("update items set state='已确认'")
        self.assertFalse(review.reconcile(c,self.mid,original,proposal,app.add_line,True)[0])
 def test_live_tracks(self):
    bank=speech.SpeakerBank()
    with app.db() as c:cfg=engine.settings(c)
    a=sample('zh_sample.wav')[:80000];b=sample('jfk.wav')[:80000]
    t=time.perf_counter()
    for i,(track,audio) in enumerate([('system',a),('system',b),('system',a),('mic',a)]):
        app.decode(self.mid,track,i*80000,audio,bank,cfg)
    with app.db() as c:rows=app.rows(c,'select * from lines order by start')
    labels=[r['speaker'] for r in rows]
    print('live A-B-A | mic A',labels,round(time.perf_counter()-t,2),'seconds',flush=True)
    # A single VAD input can contain more than one diarization window. Short
    # evidence may abstain but must never switch identities within the same clip.
    for index,expected in enumerate([1,2,1,3]):
        found={r['speaker'] for r in rows if r['start']//80000==index}
        self.assertEqual(found-{'未识别'},{'发言人 '+str(expected)})
    x,y=np.eye(2,dtype='float32')
    other=speech.SpeakerBank()
    other.assign(x);other.assign(y)
    self.assertEqual(other.assign((x+y)/np.sqrt(2)),'未识别')
    self.assertEqual(other.assign(None),'未识别')

 def test_mixed(self):
    from types import SimpleNamespace as S
    turns=[S(speaker=0,start=0,end=3.9),S(speaker=1,start=.1,end=4)]
    with patch.object(speech,'diarizer') as model:
        model.return_value.process.return_value.sort_by_start_time.return_value=turns
        chunks=list(speech.attributed_turns(np.ones(64000,dtype='float32')))
        self.assertTrue(all(t[2] for t in chunks))
        self.assertEqual(sum(len(t[1]) for t in chunks),64000)

 def test_recording_only(self):
    sf.write(app.audio_path(self.mid,'file'),sample('zh_sample.wav')[:80000],16000)
    with app.db() as c:
        c.execute("update meetings set status='转写中'")
        app.engine.configure(c,dict(cloudAudio=True,audioConsent=True,cloudReview=True,
            audioURL='wss://dashscope.aliyuncs.com/api-ws/v1/inference',audioToken='test-only',
            audioModel='paraformer-realtime-v2',reviewAudio=True),True)
    result=dict(transcripts=[dict(sentences=[dict(begin_time=0,end_time=5000,speaker_id=0,text='今天开会。')])])
    with patch('file_speech.full',return_value=result) as send:
        app.process_file(self.mid,['file'])
        self.assertEqual(self.wait()['phase'],'已采用')
        send.assert_called_once()
    with app.db() as c:self.assertEqual(c.execute('select text from lines').fetchone()[0],'今天开会。')

 def test_ali(self):
    a=sample('zh_sample.wav')[:80000];b=sample('jfk.wav')[:80000]
    sf.write(app.audio_path(self.mid,'system'),np.concatenate([a,b,a]),16000)
    with app.db() as c:
        for name,wav in [('测试甲',a),('测试乙',b)]:
            c.execute("insert into voices(name,space,vector) values(?,?,?)",(name,app.SPACE,app.seal_voice(speech.embedding(wav).tobytes())))
    self.line('原始转录。')
    def result(ids):return dict(transcripts=[dict(sentences=[dict(begin_time=i*5000,end_time=(i+1)*5000,speaker_id=n,text='第'+str(i)+'句。') for i,n in enumerate(ids)])])
    app.second_pass.start(self.mid,result([0,1,0]),'system')
    data=self.wait();lines=json.loads(data['proposal'])
    self.assertEqual(data['phase'],'待核对')
    self.assertEqual([r['speaker'] for r in lines],['测试甲','测试乙','测试甲'])
    self.assertEqual([r['cluster'] for r in lines],['0','1','0'])
    app.second_pass.start(self.mid,result([0,0,0]),'system')
    rows=json.loads(self.wait()['proposal'])
    self.assertEqual([r['speaker'] for r in rows],['发言人 1']*3)
    self.assertTrue(all('不同声纹' in r['evidence'] for r in rows))
    with self.assertRaises(ValueError):review.parse_ali(result([1,1]),10000)
 def test_local(self):
    a=sample('zh_sample.wav')[:80000];b=sample('jfk.wav')[:80000]
    gap=np.zeros(11000,dtype='float32')
    sf.write(app.audio_path(self.mid,'system'),np.concatenate([a,gap,b,gap,a,gap]),16000)
    self.line('原稿包含测试录音。')
    app.second_pass.start(self.mid)
    data=self.wait();rows=json.loads(data['proposal'])
    print('A-B-A',[(r['speaker'],r['start']//16000,r['text'][:15]) for r in rows],flush=True)
    self.assertEqual(data['phase'],'待核对')
    self.assertGreaterEqual(len(rows),3)
    self.assertEqual(rows[0]['speaker'],rows[-1]['speaker'])
    self.assertNotEqual(rows[0]['speaker'],rows[1]['speaker'])
    self.assertEqual(json.loads(data['original'])[0]['text'],'原稿包含测试录音。')
    with app.db() as c:
        stamp=engine.snapshot(c,self.mid)
    resp=app.app.test_client().post('/api/review/'+self.mid,base_url='http://127.0.0.1:'+str(app.PORT),headers={'X-Session':app.TOKEN},json={'op':'adopt','stamp':stamp})
    self.assertEqual(resp.status_code,200,resp.data)
    with app.db() as c:self.assertEqual(len(rows),c.execute('select count(*) from lines').fetchone()[0])
 def test_both_tracks(self):
    a=sample('zh_sample.wav')[:80000];b=sample('jfk.wav')[:80000]
    with app.db() as c:c.execute("update meetings set status='收尾中'")
    for track,buf in [('mic',a),('system',b)]:
        sf.write(app.audio_path(self.mid,track),buf,16000)
        app.add_line(self.mid,track,0,len(buf),speech.transcribe(buf))
    with patch('cloud_audio.transcribe',side_effect=AssertionError('cloud called')):
        app.second_pass.start(self.mid,manual=False)
        data=self.wait()
    self.assertEqual(data['phase'],'已采用')
    self.assertEqual(set(v['track'] for v in json.loads(data['proposal'])),{'mic','system'})
    self.assertEqual(len({v['speaker'] for v in json.loads(data['proposal'])}),2)
