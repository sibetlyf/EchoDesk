"""Installed model packs with a disposable database and synthetic speech only."""
from pathlib import Path
import tempfile,subprocess,os,sys,requests,time,re,socket,psutil
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
packs=root/'release/optional'
exe=[str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 else [str(root/'.venv/Scripts/python.exe'),'-X','utf8','app.py']
base='http://127.0.0.1:19879'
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
 proc=subprocess.Popen(exe+['--headless'],cwd=root,env=dict(os.environ,MEETING_DATA=str(Path(tmp)/'data'),MEETING_PORT='19879',ECHO_MODEL_DIR=str(models),ECHO_MODEL_PORT=str(port)),creationflags=subprocess.CREATE_NO_WINDOW,stderr=open('tests/productserver.log','w'))
 try:
  start=time.perf_counter()
  token=re.search('name="session" content="([^"]+)"',wait(lambda:requests.get(base,timeout=1)).text)[1]
  print('startup seconds',round(time.perf_counter()-start,2),flush=True)
  def api(endpoint,body=None):
   r=requests.request('POST' if body is not None else 'GET',base+'/api/'+endpoint,json=body,headers={'X-Session':token},timeout=30)
   assert r.ok,r.text[:120]
   return r.json()
  api("settings/save",dict(provider="rules",model=""))
  import win32com.client as com
  sample=Path(tmp)/'voice.wav'
  speaker=com.Dispatch('SAPI.SpVoice')
  speaker.Voice=next(t for t in speaker.GetVoices() if 'Huihui' in t.GetDescription())
  stream=com.Dispatch("SAPI.SpFileStream");stream.Format.Type=22;stream.Open(str(sample),3,False)
  speaker.AudioOutputStream=stream;speaker.Speak(api('assistant')['script']);stream.Close()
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
    go('notes');action('readOffice')
    p.locator('#docFile').set_input_files({'name':'进度.csv','mimeType':'text/csv','buffer':'姓名,交付内容\n方圆,验收报告'.encode()})
    p.locator('#officePreview td').first.wait_for()
    snap('office');action('copyOffice');wait(lambda:'验收报告' in p.locator('#note').input_value())
    assert not api('state')['shared']
    action('showOffice')
    for fmt in ['docx','xlsx','pptx','md']:
        with p.expect_download(timeout=18000) as info:click(f'[data-action=exportOffice][data-id={fmt}]')
        saved=Path(tmp)/('round.'+fmt)
        info.value.save_as(saved)
        check=requests.post(base+'/api/document/read',headers={'X-Session':token},files={'file':(saved.name,saved.read_bytes())})
        assert check.ok and '验收报告' in check.json()['body'],(fmt,check.text[:200])
    print('Office exports and reimport PASS',flush=True);action('close')
    go('voice');action('coLive');p.locator('#ownConsent').check()
    action('enrollOwn');p.wait_for_timeout(200);assert '录制' in p.locator('#message').inner_text()
    d=requests.post(base+'/api/enroll',headers={'X-Session':token},files={'file':('test.wav',sample.read_bytes())},data={'consent':'own-local'})
    assert d.ok,d.text
    click('#dialog [data-action=coLive]');p.locator('#ownA').fill('会议决定周五发布新版本。')
    action('sampleOwn');p.locator('#preview').wait_for(state='visible',timeout=35000)
    wait(lambda:p.locator('#preview').evaluate('(el)=>el.duration>1'))
    snap('own-voice')
    assert not p.locator('[data-action=armOwn]').count()
    p.once('dialog',lambda d:d.accept());action('dismissOwn')
    p.locator('#ownConsent').wait_for();assert not api('assistant')['created']
    print('synthetic voice preview + revoke PASS',flush=True)
    action('close');go('hub');action('new');p.locator('#mode').select_option('text')
    p.locator('textarea[name=text]').fill('陈可：本周决定桌面端优先发布。\n周宁：我负责周五提交报价单给采购。\n林川：风险是授权中断，需要复查。')
    action('create');p.locator('#meeting-header').wait_for();action('canvas')
    p.locator('#composition input').fill('报价单')
    p.locator('#composition').get_by_text('应用筛选',exact=True).first.click()
    wait(lambda:'匹配 1 条' in p.locator('#canvasHint').inner_text())
    assert '桌面端' not in p.locator('#composition').inner_text()
    p.locator('#composition').get_by_text('收藏',exact=True).first.click()
    wait(lambda:api('marks'))
    click('[data-action=makeCanvas][data-id="按发言人"]')
    p.locator('#composition').get_by_text('周宁',exact=True).first.click()
    p.locator('#composition').get_by_text('记笔记',exact=True).first.click()
    wait(lambda:'报价单' in api('state')['meetings'][0]['note'])
    snap('tabs')
    print('filter tabs action data binding PASS',flush=True)
    action('close')
    doc=api('notes',dict(title='星河交付方案',body='先导入数据，再进行联调。'))
    api('knowledge',dict(id=doc['id'],share=True))
    go('hub');action('offline');p.locator('#manual').wait_for()
    p.locator('#manual').fill('陈可：我负责周五提交星河测试报告。\n陈可：参考之前的《星河交付方案》，星河测试报告目前进度百分之七十。\n陈可：明天下午三点开星河评审会。')
    action('append')
    p.locator('#signalNotice button').wait_for()
    action('allSignals')
    assert '70%' in p.locator('#dialog').inner_text() and '星河交付方案' in p.locator('#dialog').inner_text()
    assert p.locator('.routeCard').count()==3 and '报价单' not in p.locator('#dialog').inner_text()
    snap('linked')
    action('close')
    original=api('calendar')['events'][0]
    p.locator('#manual').fill('陈可：星河评审会改到下午四点。')
    action('append')
    mid=api('state')['meetings'][0]['id']
    def proposed():
     return any(s['kind']=='改期建议' for s in api('state?id='+mid)['signals'])
    wait(proposed)
    assert '改期建议' not in p.locator('#signalNotice').inner_text()
    action('allSignals')
    p.locator('.routeTabs13 button').filter(has_text='日程').click()
    p.locator('.routeCard').filter(has_text='改期建议').get_by_text('核对变更',exact=True).click()
    assert p.locator('#changeWhen').input_value().endswith('16:00')
    assert api('calendar')['events'][0]['due']==original['due']
    action('approveSignal')
    wait(lambda:api('calendar')['events'][0]['due'].endswith('16:00:00'))
    assert api('calendar')['events'][0]['id']==original['id']
    print('reschedule without duplicate PASS',flush=True)
    wait(lambda:not proposed())
    action('allSignals')
    p.get_by_text('查看日程',exact=True).first.click()
    p.locator('.agenda-entry').filter(has_text='星河评审会').first.wait_for()
    assert p.locator('.agenda-entry').get_by_text('移出日历',exact=True).count()==1 and len(api('calendar')['events'])==1
    go('board');p.get_by_text('会议提及 · 70%',exact=True).first.wait_for()
    action('allSignals');p.get_by_text('打开文档',exact=True).first.click()
    wait(lambda:'先导入数据' in p.locator('#note').input_value())
    assert '先导入数据' in p.locator('#note').evaluate('(e)=>e.value.slice(e.selectionStart,e.selectionEnd)')
    print('live -> agenda + progress + previous document PASS',flush=True)
    go('hub');action('new');p.locator('#mode').select_option('file')
    p.locator('#file input').set_input_files(str(sample))
    action('create');p.locator('#meeting-header [data-action=review12]').wait_for(timeout=25000)
    with p.expect_download() as srt:
     action('exportText')
     p.locator('[data-action=transcriptFile][data-id=srt]').click()
    assert ' --> ' in Path(srt.value.path()).read_text('utf-8-sig')
    action('review12');action('rerun12')
    wait(lambda:api('state')['meetings'][0]['status']=='已整理')
    p.locator('#readModes').get_by_text('最初原稿',exact=False).first.wait_for()
    import json
    test_result=dict(transcripts=[dict(sentences=[dict(begin_time=0,end_time=4050,speaker_id=7,text='大家好，我们先核对本周交付进度。')])])
    p.locator('#aliResult').set_input_files({'name':'fixture.json','mimeType':'application/json','buffer':json.dumps(test_result).encode()})
    p.locator('#readLines').get_by_text('云端编号 7',exact=False).first.wait_for(timeout=16000)
    snap('review-speaker');p.once('dialog',lambda d:d.accept());action('adopt12')
    wait(lambda:api('state?id='+api('state')['meetings'][0]['id'])['revision'][0]['phase']=='已采用')
    p.locator('[data-action=adopt12]').wait_for(state='hidden')
    p.locator('summary').filter(has_text='纠正姓名').first.click()
    p.locator('#person12').fill('本机测试甲');action('fix12')
    wait(lambda:api('state?id='+api('state')['meetings'][0]['id'])['lines'][0]['speaker']=='本机测试甲')
    print('full local re-read + Ali JSON speaker ID + manual label PASS',flush=True)
    action('close');go('hub');action('offline');p.locator('#manual').wait_for()
    target=api('state')['meetings'][0]['id']
    start=time.monotonic()
    api('room/'+target+'/line',dict(text='\n'.join('郑青：校验第%04d段录音'%i for i in range(3600))))
    p.get_by_text('校验第3599段录音',exact=True).wait_for(timeout=22000)
    took=time.monotonic()-start
    assert p.locator('#lines .line').count()==120
    p.locator('#find').fill('校验第0002段录音')
    action('find')
    p.locator('#lines .focus').filter(has_text='校验第0002段录音').wait_for()
    p.get_by_text('后续发言',exact=True).first.click()
    p.get_by_text('校验第0120段录音',exact=True).wait_for()
    p.get_by_text('最新发言',exact=True).first.click()
    p.get_by_text('校验第3599段录音',exact=True).wait_for()
    target=api('state')['meetings'][0]['id']
    api('room/'+target+'/line',dict(text='郑青：这是增量测试结尾'))
    p.get_by_text('这是增量测试结尾',exact=True).wait_for()
    assert p.locator('#lines .line').count()==120
    for fmt in ['txt','md','report']:
     if fmt=='report':
      action('stop')
      p.locator('#meeting-header [data-action=export]').wait_for(timeout=25000)
     with p.expect_download() as download:
      if fmt=='report':action('export')
      else:
       action('exportText')
       p.locator(f'[data-action=transcriptFile][data-id="{fmt}"]').click()
     raw=Path(download.value.path()).read_text('utf-8-sig')
     assert '校验第0000段录音' in raw and '校验第3599段录音' in raw and '这是增量测试结尾' in raw
     assert raw.count('段录音')==3600
    print('3600 rows append to UI seconds',round(took,2),'search + paging + delta PASS',flush=True)
    assert not errors,errors
   except Exception:
    print('errors',errors,p.locator('#dialog').inner_text()[:420] if p.locator('dialog[open]').count() else '',flush=True)
    snap('product-fail');raise
   finally:b.close()
 finally:
  proc.terminate();proc.wait(timeout=8)
  # Windows can keep mapped SQLite files busy briefly after process exit.
  time.sleep(.6)
