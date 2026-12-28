"""Exercise actual settings, cards, voice and agent controls in isolated Edge."""
import json,sys,tempfile,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from upgrade_local import run

class Models(BaseHTTPRequestHandler):
    def do_GET(self):
        assert self.path=='/v1/models'
        assert self.headers['Authorization']=='Bearer dummy'
        time.sleep(.45)  # let device settings finish loading during model discovery
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({'data':[{'id':'alpha'},{'id':'beta'}]}).encode())

with ThreadingHTTPServer(('127.0.0.1',0),Models) as server,tempfile.TemporaryDirectory() as tmp,run(sys.argv[1] if len(sys.argv)>1 else '',tmp) as api,sync_playwright() as pw:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1350,'height':880},device_scale_factor=1.5)
    p.set_default_timeout(9000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    def click(a):p.locator(f'[data-action="{a}"]:visible').first.click()
    def nav(a):p.locator(f'#navigation [data-action="{a}"]').click()
    p.goto(api.base)
    p.get_by_text('跳过引导',exact=True).first.click()
    nav('settings')
    p.select_option('#provider','arkplan')
    expect(p.locator('[name=model]')).to_have_value('ark-code-latest')
    expect(p.locator('[name=allowRemote]')).to_have_count(0)
    p.fill('[name=key]','dummy')
    with p.expect_response('**/api/settings/save') as save:click('saveConfig')
    assert save.value.ok,save.value.text()
    p.reload()
    nav('settings')
    expect(p.locator('#provider')).to_have_value('arkplan')
    with p.expect_response('**/api/settings/save') as save:click('saveConfig')
    assert save.value.ok,save.value.text()
    p.reload()
    nav('settings')
    p.select_option('#provider','compatible')
    p.fill('[name=endpoint]',f'http://127.0.0.1:{server.server_port}/v1')
    p.fill('[name=key]','dummy')
    with p.expect_response('**/api/settings/discover') as discovery:
        click('probeModels')
        p.evaluate("document.querySelector('#config [name=ttsModel]').value='other-voice-model'")
    print(discovery.value.status,discovery.value.text()[:120],p.locator('#connection').text_content(),errors,flush=True)
    p.select_option('#availableModels','beta')
    expect(p.locator('[name=model]')).to_have_value('beta')
    p.locator('.configTabs [data-id="1"]').click()
    p.select_option('#audioService','aliyun')
    expect(p.locator('[name=audioModel]')).to_have_value('paraformer-realtime-v2')
    api('settings/save',dict(provider='rules',clearKey=True))
    nav('voice')
    expect(p.locator('.modeKeys article')).to_have_count(3)
    p.screenshot(path='test-output/voice23.png',scale='css')
    click('enroll')
    p.locator('#dialog [data-action=voiceModels]').click()
    expect(p.locator('#packs12')).to_be_visible()
    expect(p.locator('#packs12 [data-id=people]')).to_be_visible()
    nav('voice')
    click('tryVoice')
    expect(p.locator('#micLevel')).to_be_visible()
    click('close')
    click('voicePrefs')
    expect(p.locator('[name=hotkeys]')).to_be_visible()
    print('PASS discovery, presets, dictation and shortcuts',flush=True)
    mid=api('join',dict(title='执行验收',url=''))['id']
    api('room/'+mid+'/line',dict(text='小王：我负责周五提交测试报告。'))
    p.reload()
    nav('library')
    p.locator(f'[data-action=meeting][data-id="{mid}"]').first.click()
    click('agentFlow')
    p.locator('#agentGoal').fill('核对待办任务')
    click('agentStart')
    p.once('dialog',lambda d:d.accept())
    click('agentApprove')
    for _ in range(60):
        if any(i['state']=='已确认' for i in api('state')['items']):break
        time.sleep(.1)
    else:raise AssertionError('Task not saved')
    nav('library')
    p.once('dialog',lambda d:d.dismiss())
    click('libraryDelete')
    expect(p.locator('.archiveCard')).to_have_count(1)
    p.once('dialog',lambda d:d.accept())
    click('libraryDelete')
    expect(p.locator('.archiveCard')).to_have_count(0)
    assert not api('state')['meetings'] and not errors,errors
    print('PASS MCP task, confirmed deletion and cancel')
    mid=api('join',dict(title='摘要验收',url=''))['id']
    content='\n'.join([f'周宁：我负责周五提交第{i}版文档。' for i in range(18)]+[f'方圆：第{i}号接口故障。' for i in range(18)])
    api('room/'+mid+'/line',dict(text=content))
    p.reload()
    nav('board')
    expect(p.locator('[data-action=edit]')).to_have_count(8)
    click('expandItems')
    expect(p.locator('[data-action=edit]')).to_have_count(36)
    click('expandItems')
    expect(p.locator('[data-action=edit]')).to_have_count(8)
    assert not errors,errors
    print('PASS 36 source items -> 8 highlights -> expand and collapse')
    b.close()
    server.shutdown()
