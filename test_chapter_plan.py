import json,unittest
from unittest.mock import patch
import app,audit_room,chapter_plan,engine,harness_tools,test_harness,video_notes


class Chapters(unittest.TestCase):
    setUp=test_harness.Flow.setUp

    def test_source_validation(self):
        cues=[dict(text='周三待定'),dict(text='周三的计划已经取消，确定改到周五。')]
        model=dict(provider='compatible')
        response=dict(overview='最终周五',chapters=[dict(index=0,title='日期',points=[dict(index=1,text='周五',decision=False)])])
        with patch.object(engine,'chat',return_value=json.dumps(response)):
            self.assertEqual(chapter_plan.enrich(cues,model)['decisions'][0]['index'],1)
        response['chapters'][0]['points'][0]['index']=2
        with patch.object(engine,'chat',return_value=json.dumps(response)):
            with self.assertRaises(ValueError):chapter_plan.enrich(cues,model)

    def test_video_and_meeting(self):
        video=video_notes.library(app.db,dict(action='import',raw='[00:01]第一条素材内容较长'))
        result=dict(model=True,overview='核对',highlights=[],decisions=[],chapters=[])
        with patch.object(chapter_plan,'enrich',return_value=result.copy()) as fn:
            for kind,key in [('video',video['id']),('meeting','b')]:
                chapter_plan.handle(app.agent,dict(kind=kind,id=key,generate=True))
                self.assertTrue(chapter_plan.handle(app.agent,dict(kind=kind,id=key))['model'])
            self.assertEqual(fn.call_count,2)
        with app.db() as c:c.execute("update lines set text='替换旧内容' where m='b'")
        self.assertFalse(chapter_plan.handle(app.agent,dict(kind='meeting',id='b')).get('model'))

    def test_terms_and_privacy(self):
        with app.db() as c:
            cfg=engine.settings(c)
            nid=c.execute("insert into notes(title,body) values('词表','术语：北斗=北斗三号')").lastrowid
            self.assertNotIn('北斗三号',audit_room.glossary(c,cfg))
            c.execute("insert into library values(?,'笔记')",(nid,))
            result=audit_room.read(c,'b',cfg)
            self.assertIn('北斗三号',result['fixes'][0]['corrected'])
            self.assertNotIn('三号',result['fixes'][0]['text'])
            self.assertFalse(audit_room.read(c,'b',dict(cfg,recall=False))['memory'])
            c.execute("delete from library")
            self.assertNotIn('北斗三号',audit_room.glossary(c,cfg))

    def test_unfinished(self):
        with app.db() as c:
            cfg=engine.settings(c)
            c.execute("insert into items(line,kind,text,owner) values(?,'待办','北斗图纸交接','李')",(self.old,))
            self.assertTrue(harness_tools.execute(c,'b',cfg,'open_tasks','北斗图纸'))
            c.execute("update items set state='已完成' where line=?",(self.old,))
            self.assertFalse(harness_tools.execute(c,'b',cfg,'open_tasks','北斗图纸'))
            self.assertNotIn('open_tasks',harness_tools.allowed(dict(cfg,recall=False)))
