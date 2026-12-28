from pathlib import Path
from unittest.mock import patch
import tempfile,unittest
import minutes,app
class Minutes(unittest.TestCase):
 def test_short_meeting(self):
  result=minutes.checked('[1] 下个月安排第二次会议',[dict(id=7,speaker='陈可',text='我周三提交报告')],'表格')
  self.assertNotIn('下个月',result)
  self.assertIn('| [7] | 陈可 |',result)
 def test_history(self):
  with tempfile.TemporaryDirectory() as f,patch.multiple(app,DB=Path(f)/'case.db',DATA=Path(f)):
   app.init()
   with app.db() as c:
    for mid,txt in [('a','先试验北斗导航芯片。'),('b','我负责采购花卉。'),('c','我负责周三提交北斗导航芯片测试结果。')]:
     c.execute("insert into meetings(id,title,status) values(?,?,'已整理')",(mid,mid))
     app.add_line(mid,'text',0,1,txt,speaker='陈可',connection=c)
    lines=list(c.execute("select * from lines where m='c'"))
    refs=minutes.recall(c,'c',lines)
    self.assertEqual([r['mid'] for r in refs],['a'])
    self.assertIn('陈可 | 周三',minutes.table(c,'c'))
    stamp=app.engine.snapshot(c,'c')
    c.execute("update lines set text='已取消' where m='c'")
    self.assertNotEqual(stamp,app.engine.snapshot(c,'c'))
 def test_manual_stop(self):
  controls=[]
  with tempfile.TemporaryDirectory() as f,patch.multiple(app,DB=Path(f)/'case.db',DATA=Path(f)):
   app.init()
   live=[None]
   def begin(*args):live[0]='one';controls.append('start');return live[0]
   watcher=app.callwatch.Supervisor(app.db,begin,lambda mid,a:controls.append(a),lambda:live[0])
   for i in range(6):
    if i==3:live[0]=None
    watcher.apply('wemeet','腾讯会议','auto','live',i,90,{})
   self.assertEqual(controls,['start'])
   self.assertEqual(watcher.lives['wemeet'].phase,'blocked')

 def test_long_range_named_history(self):
  with tempfile.TemporaryDirectory() as f,patch.multiple(app,DB=Path(f)/'case.db',DATA=Path(f)):
   app.init()
   with app.db() as c:
    for mid,title in [('a','立项复盘'),('b','周例会'),('c','本次例会'),('d','后来的会议')]:
     c.execute("insert into meetings(id,title,status) values(?,?,'已整理')",(mid,title))
    def write(mid,start,text):
     return c.execute("insert into lines(m,start,stop,track,speaker,text) values(?,?,?,'text','方圆',?)",(mid,start,start+1,text)).lastrowid
    key=write('a',0,'星河交付方案由采购 | 研发共同签字。')
    for i in range(1600):write('b',i,'核对考勤记录。')
    write('c',0,'回顾上次的《星河交付方案》。')
    for i in range(100):write('c',i+1,'今天先看排班。')
    write('d',0,'星河交付方案不再实施。')
    lines=c.execute("select * from lines where m='c' order by start").fetchall()
    history=minutes.recall(c,'c',lines)
    self.assertEqual([r['id'] for r in history],[key])
    cfg={'format':'custom','template':'## 历史决策\n| 会议名称 | 发言人 | 原文 | 依据 |'}
    body,audit=minutes.assemble(c,'c',lines,cfg,'',history)
    self.assertIn(f'| 立项复盘 | 方圆 | 星河交付方案由采购 \\| 研发共同签字。 | [历史 {key}] |',body)
    self.assertNotIn('不再实施',body)
    self.assertEqual(audit['history'],1)
    c.execute("update lines set text='重新核实' where id=?",(key,))
    self.assertEqual(minutes.recall(c,'c',lines),[])
