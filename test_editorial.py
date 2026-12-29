import unittest
import test_quality
import app
import editorial
import minutes
from analysis_engine import facts
from reminders import parse


class WrittenMinutes(unittest.TestCase):
    setUp = test_quality.Quality.setUp

    def test_from_speech_to_report(self):
        utterances = [
            '喂喂喂，123。',
            '我就。',
            '然后明天的工作主要就是呃就继续在两个项目的模型上训练。',
            '还有这两种方案的结合吧，然后包括给检索模型做筛选，看哪个效果比较好。',
            '明天上午十点的话，记得提醒我，然后在飞书会议的001122334这个会上开会。',
        ]
        with app.db() as c:
            for mid in ('old','new'):
                c.execute("insert into meetings(id,title,status) values(?,'client.exe 15:12:12','已整理')",(mid,))
            app.add_line('old','mic',0,1,'然后就是这个，明天还有餐厅的预订。',connection=c)
            for i,text in enumerate(utterances):
                app.add_line('new','mic',16000*i,16000*(i+1),text,speaker='发言人 1',connection=c)
            rows = list(c.execute("select * from lines where m='new' order by start"))
            self.assertEqual(minutes.recall(c,'new',rows),[])
            body,audit = minutes.assemble(c,'new',rows,{'format':'standard'},'',[])
            self.assertEqual(audit['taskCount'],3,body)
            self.assertIn('继续训练两个项目的模型 | 待确认 | 明天',body)
            self.assertIn('对比检索模型的效果并筛选 | 待确认 | 待确认',body)
            self.assertIn('参加飞书会议（会议号 001122334） | 待确认 | 明天上午十点',body)
            self.assertNotRegex(body,'喂|然后|我就|记得提醒|呃')
            self.assertEqual([r['text'] for r in rows],utterances)
            c.execute("delete from items where line=?",(rows[3]['id'],))
            c.execute("update items set due='',text='在飞书会议的001122334这个会上开会' where line=?",(rows[4]['id'],))
            editorial.refresh_drafts(c,'new')
            editorial.refresh_drafts(c,'new')
            self.assertEqual(minutes.assemble(c,'new',rows,{'format':'standard'},'',[])[0],body)
            card=c.execute("select label,value from signal_cards where mid='new' and kind='日程建议'").fetchone()
            self.assertIn('001122334',card['label'])
            self.assertIn('10:00',card['value'])

            c.execute("update items set text='手工事项',due='周日' where line=?",(rows[4]['id'],))
            c.execute("insert into human_items select id from items where line=?",(rows[4]['id'],))
            c.execute("update items set state='已忽略' where line=?",(rows[3]['id'],))
            editorial.refresh_drafts(c,'new')
            actions = minutes.assignments(c,'new')
            self.assertEqual(len(actions),2)
            self.assertIn(('手工事项','周日'),[(item['text'],item['due']) for item in actions])

    def test_speaker_boundary(self):
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('m','讨论','已整理')")
            for i,(speaker,text) in enumerate([('林一','明天继续训练分类模型。'),('方二','还有几种方案可以比较。')]):
                app.add_line('m','mic',16000*i,16000*(i+1),text,speaker=speaker,connection=c)
            self.assertEqual(len(minutes.assignments(c,'m')),1)
            editorial.refresh_drafts(c,'m')
            self.assertEqual(len(minutes.assignments(c,'m')),1)

    def test_guardrails(self):
        for phrase in ('还有筛选两种方案。','明天不继续训练模型。','如果明天继续训练模型。'):
            self.assertFalse(any(r[0]=='待办' for r in facts(phrase)))
        self.assertFalse(parse('如果明天上午九点的话，记得提醒我参加会议。'))
        self.assertEqual(editorial.clean('还有三天到期。'),'还有三天到期。')
        self.assertEqual(editorial.clean('额度未获批准。'),'额度未获批准。')
        self.assertEqual(editorial.written('然后呢，我这边负责整理一下。',task=True),'整理')
        rows = [dict(id=5,text='然后呢，周二暂不发布 2.1。')]
        self.assertFalse(editorial.summaries('[5] 周二发布 2.1。',rows))
        self.assertFalse(editorial.summaries('[5] 周二暂不发布 2.2。',rows))
        self.assertEqual(editorial.summaries('[5] 周二暂不发布 2.1。',rows),{'5':'周二暂不发布 2.1。'})
