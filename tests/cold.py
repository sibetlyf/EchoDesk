"""Offline first run, no initialized database, no model paths outside temporary storage."""
from pathlib import Path
import tempfile,subprocess,os,sys,requests,time,re,socket,psutil
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
packs=root/'release/optional'
exe=[str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 else [str(root/'.venv/Scripts/python.exe'),'-X','utf8','app.py']
base='http://127.0.0.1:19867'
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
 models=Path(tmp)/'models'
 with socket.socket() as sock:
  sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 proc=subprocess.Popen(exe+['--headless'],cwd=root,env=dict(os.environ,MEETING_DATA=str(Path(tmp)/'data'),MEETING_PORT='19867',ECHO_MODEL_DIR=str(models),ECHO_MODEL_PORT=str(port)),creationflags=subprocess.CREATE_NO_WINDOW,stderr=open('tests/coldserver.log','w'))
 try:
  start=time.perf_counter()
  token=re.search('name="session" content="([^"]+)"',wait(lambda:requests.get(base,timeout=1)).text)[1]
  print('startup seconds',round(time.perf_counter()-start,2),flush=True)
  def api(endpoint,body=None):
   r=requests.request('POST' if body is not None else 'GET',base+'/api/'+endpoint,json=body,headers={'X-Session':token},timeout=30)
   assert r.ok,r.text[:120]
   return r.json()
  assert [i['id'] for i in api('packs')['items'] if i['ready']]==['vad']
  assert api('state')['settings']['provider']=='rules'

  with sync_playwright() as pw:
   b=pw.chromium.launch(channel='msedge',headless=True)
   p=b.new_page(viewport={'width':1440,'height':970});p.set_default_timeout(8500)
   errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
   def click(selector):p.locator(selector).first.click()
   def action(k):click('[data-action="'+k+'"]:visible')
   def go(k):click('#navigation [data-action="'+k+'"]')
   def snap(name):p.wait_for_timeout(300);p.screenshot(path='test-output/'+name+'.png')
   def prediction(field,part=''):
    f=p.locator(field);f.focus();f.fill(part)
    if not part:f.press('Space');f.press('Backspace')
    p.locator('.predict12 button').first.wait_for()
    f.press('Tab')
    assert f.input_value().strip() and f.input_value()!=part
    f.fill('待');p.locator('.predict12').first.wait_for()
    f.press('Escape');assert f.input_value()=='待' and not p.locator('.predict12').count()
   try:
    p.goto(base)
    p.get_by_text('转写模型尚未安装',exact=False).first.wait_for()
    go('settings')
    click('[data-action=configTab][data-id="3"]')
    p.locator('#packs12 .rule').first.wait_for();snap('models-empty')
    assert requests.post(base+'/api/packs',headers={'X-Session':token},files={'file':('broken.echomodel',b'invalid')}).status_code==400
    click('.configTabs [data-action=configTab][data-id="0"]')
    for provider in ['ali','volcano','compatible','rules']:p.locator('#provider').select_option(provider)
    action('saveConfig');p.get_by_text('配置已保存',exact=True).first.wait_for()
    click('.configTabs [data-action=configTab][data-id="3"]')
    for name in ['speech','people','whisper','qwen','voice']:
     with p.expect_response(lambda r:r.request.method=='POST' and '/api/packs' in r.url,timeout=105000) as answer:
      p.locator('#modelFile12').set_input_files(str(packs/('EchoDesk-'+name+'.echomodel')),timeout=105000)
     assert answer.value.ok,answer.value.text()[:200]
     p.wait_for_timeout(280)
     print('model pack',name,'OK',flush=True)
    assert all(i['ready'] for i in api('packs')['items'])
    action('useQwen')
    with p.expect_response('**/api/settings/test',timeout=60000) as conn:action('testConfig')
    assert conn.value.ok,conn.value.text()
    p.locator('#connection').filter(has_text='成功').wait_for(timeout=60000)
    snap('models-installed')
    click('[data-action=configTab][data-id="2"]')
    prediction('[name=template]')
    p.locator('[name=format]').select_option('custom')
    p.locator('[name=template]').fill('## 决策\n## 行动项\n## 风险')
    action('saveConfig');p.get_by_text('配置已保存',exact=True).first.wait_for()
    assert api('state')['settings']['provider']=='bundled'
    go('notes')
    p.locator('#noteTitle').fill('星岩芯片验证')
    p.locator('#note').fill('星岩芯片验收计划中，配送是首要风险。')
    action('saveNote')
    p.locator('#saved').filter(has_text='已保存').wait_for()
    action('share12')
    wait(lambda:api('knowledge')['items'])
    p.locator('#note').select_text()
    action('noteBot12');prediction('#noteAsk12')
    p.locator('#noteAsk12').fill('提取风险');action('noteRun12')
    p.locator('[data-action=replace12]').wait_for(timeout=60000)
    action('close')
    go('notes');go('knowledge12');prediction('#libraryAsk12')
    p.locator('#libraryAsk12').fill('星岩');action('find12')
    p.locator('.kb12').first.wait_for()
    snap('knowledge');action('close')
    go('search');prediction('#query','谁')
    go('hub');action('offline')
    p.locator('#manual').fill('陈可：决定继续星岩芯片验证。\n周宁：我负责周五提交测试报告。\n林晓：风险是审批未通过。')
    action('append');p.locator('#lines').get_by_text('我负责周五提交测试报告。',exact=False).first.wait_for()
    click('[data-action=pane][data-id=questions]')
    prediction('#askText','谁')
    p.locator('#askText').fill('谁负责提交报告？')
    p.wait_for_timeout(280);snap('predictions')
    with p.expect_response('**/api/search',timeout=50000) as asked:action('askNow')
    assert asked.value.ok,asked.value.text()
    p.locator('#thread article').first.wait_for(timeout=70000)
    action('stop')
    p.locator('#summary11 table').first.wait_for(timeout=80000)
    assert p.locator('#summary11 h2').all_text_contents()==['决策','行动项','风险']
    assert '周宁' in p.locator('#summary11').inner_text()
    snap('custom-report')
    action('context12')
    p.locator('.kb12').first.wait_for();snap('history');action('close')
    action('canvas');prediction('#intent');action('close')
    assert len(api('knowledge')['items'])>=2
    assert not errors,errors
    print('COLD PASS',flush=True)
   except Exception:
    print('errors',errors,flush=True)
    snap('cold-fail');raise
   finally:b.close()
 finally:
  children=psutil.Process(proc.pid).children(recursive=True) if proc.poll() is None else []
  for c in children:
   try:
    if c.name().lower()=='ollama.exe':c.terminate()
   except psutil.Error:pass
  proc.terminate();proc.wait(timeout=10)
  psutil.wait_procs(children,timeout=4)
  if (Path(tmp)/'data/app.log').exists():print((Path(tmp)/'data/app.log').read_text('utf8')[-380:])
