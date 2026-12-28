"""Real Edge + production API + loopback protocol fixtures, isolated DB."""
import json, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from upgrade_local import run

seen=[]
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        seen.append(self.path)
        assert data['model']=='fixture'
        text='连接成功'
        if self.path=='/v1/messages':
            assert self.headers['x-api-key']=='dummy'
            assert not self.headers.get('Authorization')
            if '识别每段发言' in data['system']:
                line=json.loads(data['messages'][0]['content'])[0]
                text=json.dumps({'facts':[dict(id=line['id'],quote=line['text'],kind='待办',owner='小周')]})
            elif '原文编号' in data['system']:
                text='[1]'
            out=dict(content=[dict(type='text',text=text)])
        elif self.path=='/v1/responses':
            assert data['store'] is False and data['instructions'] and data['input']
            out=dict(output=[dict(type='message',content=[dict(type='output_text',text=text)])])
        else:
            assert self.path=='/v1/chat/completions' and self.headers['Authorization']=='Bearer dummy'
            out=dict(choices=[dict(message=dict(content=text))])
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(out).encode())

server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as tmp,run(sys.argv[1] if len(sys.argv)>1 else '',tmp) as api,sync_playwright() as pw:
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1440,'height':940})
    p.set_default_timeout(7000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.add_init_script("""Object.defineProperty(navigator,'clipboard',{value:{readText:async()=>window.invite}})""")
    p.goto(api.base)
    p.get_by_text('跳过引导',exact=True).first.click()
    def click(name):
        p.locator(f'[data-action="{name}"]:visible').first.click()
    click('joinDialog')
    p.evaluate("window.invite='腾讯会议\\nhttps://meeting.tencent.com/dm/test。\\n会议号：１２３-４５６-７８９'")
    click('readInvite')
    expect(p.locator('#joinForm [name=platform]')).to_have_value('wemeet')
    assert p.locator('#joinForm #roomLink').input_value().endswith('123456789')
    p.evaluate("window.invite='https://meeting.tencent.com.attacker.invalid/x'")
    click('readInvite')
    expect(p.locator('#message')).to_contain_text('域名')
    assert 'attacker' not in p.locator('#joinForm #roomLink').input_value()
    click('close')
    p.locator('#navigation [data-action=settings]').click()
    def field(name):return p.locator(f'#config [name="{name}"]')
    for name in ('ali','volcano','deepseek','openai','anthropic','compatible'):
        field('provider').select_option(name)
        assert field('endpoint').is_editable()==(name=='compatible')
    for name,value in [('endpoint',f'http://127.0.0.1:{server.server_port}/v1'),('model','fixture'),('key','dummy')]:
        field(name).fill(value)
    for mode in ('chat','responses','anthropic'):
        field('protocol').select_option(mode)
        with p.expect_response('**/api/settings/test') as response:click('testConfig')
        assert response.value.json()['message']=='连接成功'
    field('semantic').check()
    with p.expect_response('**/api/settings/save') as response:click('saveConfig')
    assert response.value.ok,response.value.text()
    state=api('state')
    assert 'dummy' not in str(state) and state['settings']['semantic']
    mid=api('join',dict(title='周会',url=''))['id']
    api('room/'+mid+'/line',dict(text='图纸这块就包在小周身上。'))
    api('meeting/'+mid+'/stop',{})
    for i in range(60):
        state=api('state')
        if any(x['phase']=='已整理' for x in state['reports']):break
        time.sleep(.2)
    else:raise AssertionError(state['reports'])
    assert any(x['kind']=='待办' and x['owner']=='小周' for x in state['items']),state['items']
    assert seen==['/v1/chat/completions','/v1/responses']+['/v1/messages']*3,seen
    assert not errors,errors
    print('OK clipboard fixture, protocols, saved secret isolation, transcript, task, report',seen)
    b.close()
server.shutdown()
server.server_close()
