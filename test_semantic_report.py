"""Offline contract tests. Cloud evaluations are separate."""
from datetime import datetime, timedelta
import json
import unittest
import app, engine, minutes, radar, semantic_report as sr, test_quality


class Planner(unittest.TestCase):
    setUp=test_quality.Quality.setUp

    def test_context_and_followup(self):
        cfg=dict(engine.DEFAULTS,provider='ali',contextCloud=True)
        memory=([dict(text='旧议题')],[dict(excerpt='术语表')],['上次进度'])
        self.assertFalse(sr.context(dict(cfg,contextCloud=False),*memory))
        self.assertFalse(sr.context(dict(cfg,recall=False),*memory))
        self.assertFalse(sr.context(dict(cfg,knowledge=False),*memory)['knowledge'])
        text=['明天先确认场地。','还要安排交通。','明天上午九点参加腾讯会议，会议号123456001。','下周评审取消。']
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('a','活动准备','已整理')")
            for i,t in enumerate(text):
                app.add_line('a','mic',i*16000,(i+1)*16000,t,speaker='林晓',connection=c)
            lines=c.execute('select * from lines order by start').fetchall()
            one,two,three,_=[r['id'] for r in lines]
            entries=[dict(kind='要点',title='安排活动场地与交通',refs=[one,two]),
                     dict(kind='待办',title='核实会场',refs=[one]),
                     dict(kind='待办',title='落实出行安排',refs=[two])]
            def chat(config,system,user,limit):
                if system==sr.SYSTEM:
                    self.assertEqual(json.loads(user)['background']['knowledge'],['术语表'])
                if system==sr.TIMING:
                    return json.dumps(dict(actions=[dict(id=[one,two][i],title=entries[i+1]['title'],source=[one,two][i],due='明天') for i in range(2)],
                        events=[dict(id=three,title='参加腾讯会议 123456001',due='明天上午九点')]))
                return json.dumps(dict(entries=entries))
            out=sr.generate(lines,cfg,*memory,chat,lambda:True)
            for _ in range(2):
                sr.apply(c,'a',out,cfg)
            body,_=minutes.assemble(c,'a',lines,dict(cfg,analysis=out),'',[])
            self.assertIn('落实出行安排 | 待确认 | 明天',body)
            self.assertIn('安排活动场地与交通',body)
            self.assertEqual(len(minutes.assignments(c,'a')),2)
            self.assertEqual(c.execute('select count(*) from calendar').fetchone()[0],1)
            due=datetime.fromisoformat(radar.next_wakeup(c))
        notifications=[]
        for instant in [due-timedelta(seconds=1),due,due]:
            radar.remind(app.db,notifications.append,instant)
        self.assertEqual(len(notifications),1)
        self.assertIn('123456001',notifications[0])

    def test_untrusted_claims(self):
        rows={1:[1,'甲','我明天出差。'],2:[2,'乙','还有安排接送。']}
        fake=[dict(kind='要点',refs=[55],title='签字'),dict(kind='决议',refs=[2],title='通过3万元补贴')]
        self.assertFalse(list(sr.validate(json.dumps(dict(entries=fake)),rows,set(rows))))
        item=dict(kind='待办',title='安排接送',refs=[2],due='')
        sr.resolve_times({},[item],rows,set(rows),lambda *a:json.dumps(dict(actions=[
            dict(id=2,title="安排接送",source=1,due='明天')],events=[])))
        self.assertFalse(item['due'])

    def test_prior_status_is_not_the_current_status(self):
        rows={4:[4,'陈曦','资料复核已经完成。']}
        prev=dict(history=['资料复核未完成。'])
        def check(title):
            return sr.reconcile({},[],rows,prev,lambda *a:json.dumps(dict(entries=[
                dict(kind='要点',refs=[4],title=title)])))
        self.assertEqual(check('资料复核未完成。'),[])
        self.assertEqual(check('资料复核已完成。')[0]['refs'],[4])
        self.assertEqual(check('资料复核已完成，已满足发布条件。')[0]['title'],'资料复核已完成。')

    def test_recover_missing_actions(self):
        rows={11:[11,'林晓','明天先修订教材。'],12:[12,'林晓','还要联系学校。']}
        reply=dict(actions=[dict(id=11,title='修订教材',source=11,due='明天'),
                            dict(id=12,title='联系学校',source=12,due='明天')])
        out=sr.resolve_times({},[],rows,set(rows),lambda *args:json.dumps(reply))
        self.assertEqual([x['due'] for x in out],['明天','明天'])
        self.assertEqual(out[1]['refs'],[12,11])
        self.assertEqual(out[1]['kind'],'待办')

    def test_human_override(self):
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('a','分工','已整理')")
            app.add_line('a','text',0,10,'我负责明天提交报表。',speaker='陈曦',connection=c)
            row=c.execute("select * from items where kind='待办'").fetchone()
            c.execute("insert into human_items values(?)",(row['id'],))
            c.execute("update items set text='改交月报',due='周三' where id=?",(row['id'],))
            entry=dict(kind='待办',refs=[row['line']],title='提交报表',due='明天',owner='')
            sr.apply(c,'a',[entry],engine.DEFAULTS)
            self.assertEqual(tuple(c.execute("select text,due from items where id=?",(row['id'],)).fetchone()),('改交月报','周三'))

    def test_unclear_or_disabled(self):
        now=datetime.now()
        cfg=dict(engine.DEFAULTS)
        with app.db() as c:
            c.execute("insert into meetings(id,title,status) values('a','活动准备','已整理')")
            for i,t in enumerate(['明天上午九点可能开会。','明天上午九点开会。','明天上午九点不用开会。']):
                app.add_line('a','mic',i,i+1,t,speaker='林晓',connection=c)
                key=c.execute('select max(id) from lines').fetchone()[0]
                item=dict(refs=[key],title='会议',due='明天上午九点')
                radar.model_event(c,'a',item,dict(cfg,suggestOnly=i==1),now,now)
                radar.model_event(c,'a',dict(item,due='后天上午九点'),cfg,now,now)
            self.assertIsNone(radar.next_wakeup(c))
