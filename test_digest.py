"""Local regression cases for quoted video and meeting digests."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import digest
import minutes
from analysis_engine import facts


def cues(*lines):
    return [dict(start=i*10, end=i*10+9, speaker='甲', text=line)
            for i, line in enumerate(lines)]


class Digest(unittest.TestCase):
    def test_no_invented_decisions(self):
        lines = ['建议批准合同。', '请确认采用方案B。', '尚未批准。', '上次决定周五发布。',
                 '不能批准合同。', '已否决方案C。', '是否决定周二交付？', '我们还没做决定。',
                 '如果批准，就按原计划执行。', '最终方案还没定。', '请确认一下。']
        self.assertFalse(digest.video_digest(cues(*lines))['decisions'])
        for line in lines:
            self.assertNotIn('决议', [kind for kind,*_ in facts(line)], line)

    def test_named_reversal(self):
        rows = cues('决定采用方案A。', '一致同意发布版本2。', '建议取消方案A。',
                    '不能撤回版本2。', '撤回方案A，最终决定采用方案B。')
        result = digest.video_digest(rows)
        self.assertEqual([x['index'] for x in result['decisions']], [1,4])
        self.assertNotIn('决定采用方案A。', result['overview'])
        self.assertIn('决议',[kind for kind,*_ in facts(rows[4]['text'])])

    def test_chapter_offsets_preserve_source(self):
        rows = cues('', '嗯。', '第一章 交付范围。', '目标是完成试点。', '目标是完成试点！',
                    '接下来讨论预算。', '决定采购设备。', '决定采购设备。')
        result = digest.video_digest(rows)
        self.assertEqual(len(result['chapters']), 2)
        self.assertEqual(len(result['decisions']), 1)
        self.assertEqual(result['overview'].count('目标是完成试点'), 1)
        for point in result['highlights'] + [p for c in result['chapters'] for p in c['points']]:
            self.assertEqual(point['text'], rows[point['index']]['text'])
        self.assertEqual(digest.video_digest([]), dict(overview='',highlights=[],decisions=[],chapters=[]))

    def test_minutes_ignore_stale_model_reference(self):
        with tempfile.TemporaryDirectory() as f, patch.multiple(app,DB=Path(f)/'case.db',DATA=Path(f)):
            app.init()
            with app.db() as c:
                c.execute("insert into meetings(id,title,status) values('m','例会','已整理')")
                texts=['决定采用方案A。','撤回方案A。','最终决定采用方案B。','最终决定采用方案B。']
                for i in [0,2,1,3]:
                    app.add_line('m','text',i*16000,(i+1)*16000,texts[i],speaker='陈可',connection=c)
                lines=list(c.execute('select * from lines order by id'))
                cfg=dict(format='custom',template='## 摘要\n## 决议\n| 内容 | 时间戳 | 依据 |')
                body,audit=minutes.assemble(c,'m',lines,cfg,f"[{lines[0]['id']}]",[])
                self.assertNotIn('决定采用方案A。',body)
                self.assertNotIn(lines[0]['id'],audit['quoted'])
                self.assertIn(f"| 最终决定采用方案B。 | 2 秒 | [{lines[1]['id']}] |",body)
                self.assertEqual(body.split('## 摘要')[1].split('## 决议')[0].count('方案B'),1)

    def test_reapproval(self):
        with tempfile.TemporaryDirectory() as f, patch.multiple(app,DB=Path(f)/'case.db',DATA=Path(f)):
            app.init()
            with app.db() as c:
                c.execute("insert into meetings(id,title,status) values('m','例会','已整理')")
                for i,text in enumerate(['决定采用方案A。','撤回方案A。','决定采用方案A。']):
                    app.add_line('m','text',i,i+1,text,speaker='陈可',connection=c)
                lines=list(c.execute('select * from lines order by start'))
                body,audit=minutes.assemble(c,'m',lines,dict(format='custom',template='## 决议'),'',[])
                self.assertEqual(audit['quoted'],[lines[-1]['id']])
