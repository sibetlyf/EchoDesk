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
