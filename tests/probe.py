import subprocess,sys,time,ctypes as ct
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import callwatch
if len(sys.argv)>1:callwatch.ROOT=Path(sys.argv[1]).resolve()
for state in ['portal','live','reconnect','ended','waiting','privacy','mismatch','submitted','filled']:
 p=subprocess.Popen([str(root/'test-output/Fixture.exe'),state],stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
 try:
  hwnd=int(p.stdout.readline().strip())
  time.sleep(.18)
  assert callwatch.ui_probe([hwnd],'123456789','feishu')==''
  result=callwatch.ui_probe([hwnd],'123456789')
  print(state,result,flush=True);assert result==('opened' if state=='portal' else state)
  if state=='filled':
   assert callwatch.ui_probe([hwnd],'123456789')=='submitted'
  if state in ('submitted','filled','privacy','mismatch'):
   time.sleep(.15)
   title=ct.create_unicode_buffer(120)
   ct.windll.user32.GetWindowTextW(ct.c_void_p(hwnd),title,len(title))
   assert (title.value=='submitted')==(state in ('filled','submitted'))
 finally:
  p.terminate();p.wait(timeout=4)
print('PASS')
