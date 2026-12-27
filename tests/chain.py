"""Scheduled join on actual Windows controls. Bind only to the PID we created."""
import subprocess,sys,time,tempfile,datetime
from pathlib import Path
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import app,callwatch,assistant_tools,native_meeting as native
if len(sys.argv)>1:callwatch.ROOT=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp,patch.multiple(app,DATA=Path(tmp),DB=Path(tmp)/'test.sqlite'):
 app.init()
 for k in ['wemeet','feishu','dingtalk','cloudvideo']:
  windows={};children=[]
  def launch(url):
   p=subprocess.Popen([str(root/'test-output/Fixture.exe'),'chain'],stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
   children.append(p)
   h=int(p.stdout.readline().strip())
   windows[k]={'windows':[(h,'Test','test')]}
   return True
  with patch.object(native,'launch',launch),patch.object(callwatch,'desktop',return_value=windows),patch.dict(callwatch.APPS,{k:('受控参会','fixture.exe')}):
   try:
    url=native.invitation(dict(platform=k,url='123456789'))
    began=time.monotonic();now=datetime.datetime.now()
    with app.db() as c:
     eid=c.execute('insert into calendar(title,due,url,auto) values(?,?,?,1)',(k,now.isoformat(timespec='seconds'),url)).lastrowid
    for _ in range(2):assistant_tools.tick(app.db,None,now,lambda i,u:native.start(app.db,i,u))
    for _ in range(100):
     time.sleep(.1)
     with app.db() as c:status=c.execute('select state from calendar where id=?',(eid,)).fetchone()[0]
     if '发现会中' in status:break
    print(k,status,len(children),round(time.monotonic()-began,3),"seconds",flush=True)
    assert '发现会中' in status and len(children)==1
   finally:
    for p in children:p.terminate();p.wait(timeout=4)
print('SCHEDULED NATIVE FIXTURE PASS')
