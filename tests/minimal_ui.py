"""Exercise all layouts with an isolated meeting."""
from pathlib import Path
from contextlib import closing
import sqlite3,tempfile,subprocess,os,sys,requests,time,re,socket,psutil
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
packs=root/'release/optional'
exe=[str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 else [str(root/'.venv/Scripts/python.exe'),'-X','utf8','app.py']
base='http://127.0.0.1:19876'
def wait(fn,seconds=25):
 limit=time.monotonic()+seconds
 while time.monotonic()<limit:
  try:
   v=fn()
   if v:return v
  except requests.ConnectionError:pass
  time.sleep(.15)
 raise AssertionError('timeout')
with tempfile.TemporaryDirectory() as tmp:
 models=root/'models'
 with socket.socket() as sock:
  sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 proc=subprocess.Popen(exe+['--headless'],cwd=root,env=dict(os.environ,MEETING_DATA=str(Path(tmp)/'data'),MEETING_PORT='19876',ECHO_MODEL_DIR=str(models),ECHO_MODEL_PORT=str(port)),creationflags=subprocess.CREATE_NO_WINDOW,stderr=open('.scratch/min-server.log','w'))
 try:
  start=time.perf_counter()
  token=re.search('name="session" content="([^"]+)"',wait(lambda:requests.get(base,timeout=1)).text)[1]
  print('startup seconds',round(time.perf_counter()-start,2),flush=True)
  def api(endpoint,body=None):
   r=requests.request('POST' if body is not None else 'GET',base+'/api/'+endpoint,json=body,headers={'X-Session':token},timeout=30)
   assert r.ok,r.text[:120]
   return r.json()
  api("settings/save",dict(provider="rules",model=""))
  with sync_playwright() as pw:
   b=pw.chromium.launch(channel='msedge',headless=True)
   p=b.new_page(viewport={'width':1440,'height':970});p.set_default_timeout(8500)
   errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
   def click(selector):p.locator(selector).first.click()
   def action(k):click('[data-action="'+k+'"]:visible')
   def go(k):click('#navigation [data-action="'+k+'"]')
   try:
    p.goto(base)
    p.set_default_timeout(6000)
    go('agentCenter')
    p.locator('.agentDesk').wait_for()
    action('auditSettings')
    p.locator('#config').wait_for()
    go('hub')
    action('minimal30')
    click('[data-action=minimalOn][data-id=keep]')
    p.locator('.leanHome').wait_for()
    assert p.locator('.leanHome h2').all_inner_texts()==['日程','任务进度','清单']
    settings=api('state')['settings']
    assert settings['minimal'] and settings['agent'] and settings['autoTasks'] and settings['agendaCapture']
    p.reload()
    p.locator('.leanHome').wait_for()
    p.get_by_label('后一天').click()
    p.get_by_label('前一天').click()
    go('library');action('new')
    p.locator('#mode').select_option('text')
    p.locator('textarea[name=text]').fill('林晓：我负责明天提交产品申请。\n周平：明天下午三点开产品例会。')
    action('create')
    p.locator('#meeting-header').wait_for()
    wait(lambda:api('state')['reports'] and api('state')['reports'][0]['phase']=='已整理')
    assert any(i['state']=='已确认' and i['kind']=='待办' for i in api('state')['items']),api('state')['items']
    go('agentCenter')
    action('agentRoom')
    p.locator('#agentGoal').wait_for()
    action('close')
    go('hub')
    p.locator('.leanHome [data-action=done]').first.click()
    wait(lambda:any(x['state']=='已完成' for x in api('state')['items']))
    def review(phase,detail):
     with closing(sqlite3.connect(Path(tmp)/'data/meetings.sqlite')) as db, db:
      db.execute("insert or replace into rereads(mid,source,phase,detail,progress) select id,'本地兜底',?,?,100 from meetings",(phase,detail))
    review('待核对','云端不可用，已用本地模型复核')
    go('library');p.locator('.leanArchive').wait_for()
    click('.leanArchive [data-action=meeting]')
    p.locator('#meeting-header').wait_for()
    assert not p.locator('#reviewInfo').is_visible()
    assert '已用本地模型复核' not in p.locator('body').inner_text()
    go('notes');action('knowledge12')
    p.locator('#libraryAsk12').wait_for()
    action('close');go('hub');action('minimal30')
    p.locator('.home11').wait_for()
    assert not api('state')['settings'].get('minimal')
    for i in range(2):
     action('mode30')
     go('agentCenter')
     action('agentMinutes')
     p.locator('#summary11').wait_for()
     assert not p.locator('#reviewInfo').is_visible()
     go('hub')
    review('未采用','测试复核错误')
    go('agentCenter')
    action('agentMinutes')
    p.locator('#reviewInfo').filter(has_text='测试复核错误').wait_for()
    assert not errors,errors
    print('PASS minimal + simple + vivid, Agent tools, knowledge, tasks, calendar, mode persistence')
   except Exception:
    print('errors',errors,'body',p.locator('body').inner_text()[:360],flush=True)
    raise
   finally:b.close()
 finally:
  proc.terminate();proc.wait(timeout=8)
  # Windows can keep mapped SQLite files busy briefly after process exit.
  time.sleep(.6)
