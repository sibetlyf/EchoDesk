import io
import json
import unittest
from unittest.mock import patch
import numpy as np
import soundfile as sf

import app, engine, file_speech, focus_items, semantic_report, test_quality, transcript_export


class MinutesExport(unittest.TestCase):
    setUp = test_quality.Quality.setUp

    def test_cross_page(self):
        lines=[dict(id=i,speaker='甲',text='资料'*3600) for i in range(3)]
        def chat(cfg,system,prompt,limit):
            payload=json.loads(prompt)
            if system==semantic_report.SYSTEM:
                n=payload['lines'][0][0]
                return json.dumps(dict(entries=[] if n==1 else [
                    dict(kind='要点',title=['初稿','空','修订稿'][n],refs=[n])]))
            if system==semantic_report.AUDIT:
                return json.dumps(dict(entries=payload))
            if system==semantic_report.CONSOLIDATE:
                self.assertEqual(len(payload),2)
                return '{"keep":[1]}'
            return '{"actions":[],"events":[]}'
        entries=semantic_report.generate(lines,dict(engine.DEFAULTS,provider='ali'),[],[],[],chat,lambda:True)
        self.assertEqual([e['title'] for e in entries],['修订稿'])

    def test_meeting_regeneration(self):
        cfg=dict(engine.DEFAULTS,provider='ali')
        agent=engine.Agent(app.db)
        agent.config=lambda c:cfg.copy()
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('x','例会','已整理')")
            for i,text in enumerate(['还有其他问题吗？','没啥问题了。','花一点时间整理报告。','我负责周三提交清单。']):
                c.execute("insert into lines(m,start,stop,track,text,speaker) values('x',?,?,'mic',?,'甲')",(i*16000,(i+1)*16000,text))
                c.execute('insert into items(line,kind,text,owner,due) values(?,?,?,?,?)',
                          (i+1,'风险与未决' if i<2 else '待办',text,'你' if i==2 else '甲','一点' if i==2 else ''))
            c.execute("insert into human_items values(4)")
            focus_items.compact_drafts(c,'x')
            self.assertEqual([r[0] for r in c.execute("select id from items where state!='已忽略'")],[4])
            self.assertEqual(c.execute("select due from items where id=3").fetchone()[0],'')
            self.assertIn('00:00:03,000 --> 00:00:04,000',transcript_export.render(c,'x','srt'))
            self.assertEqual(transcript_export.render(c,'x','txt').count('甲'),4)
            stamp=engine.snapshot(c,'x')+'/test'
            c.execute("insert into reports values('x','整理中','上次定稿',?)",(stamp,))
        with patch.object(semantic_report,'generate',side_effect=TimeoutError()):
            agent.process('x',stamp,cfg)
        with app.db() as c:
            phase,body=c.execute("select phase,body from reports").fetchone()
            self.assertIn('失败',phase)
            self.assertEqual(body,'上次定稿')
            self.assertEqual(c.execute("select count(*) from lines").fetchone()[0],4)

    def test_no_gaps_or_id_collisions(self):
        samples=np.full(130000,5000,dtype=np.int16)
        samples[53000:59000]=0
        source=io.BytesIO()
        sf.write(source,samples,16000,format='WAV')
        source.seek(0)
        received=[]
        def recognize(wav,*args):
            received.append(sf.read(io.BytesIO(wav),dtype='int16')[0])
            return [dict(begin_time=0,end_time=100,speaker_id=1,text='讨论')]
        cfg=dict(audioURL='wss://dashscope.aliyuncs.com/api-ws/v1/inference',cloudReview=True,cloudAudio=True,audioConsent=True)
        with patch.object(file_speech,'MAX_FRAMES',64000),patch.object(file_speech,'ali',recognize):
            rows=file_speech.full(source,cfg)['transcripts'][0]['sentences']
        np.testing.assert_array_equal(np.concatenate(received),samples)
        self.assertTrue(53000<len(received[0])<59000)
        self.assertEqual(rows[1]['begin_time'],len(received[0])//16)
        self.assertEqual(len({r['speaker_id'] for r in rows}),len(rows))
