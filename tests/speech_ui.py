"""Packaged empty-model install, cloud ASR and TTS via loopback only."""
import sys,io,json,tempfile,threading,wave
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect
from upgrade_local import run

seen=[]
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body=self.rfile.read(int(self.headers['Content-Length']))
        if self.path=='/tts':
            assert self.headers.get('Authorization')=='Bearer TTS-test-only'
            data=json.loads(body)
            assert data['voice']=='alloy' and data['response_format']=='wav'
            buf=io.BytesIO()
            with wave.open(buf,'wb') as wav:
                wav.setparams((1,2,24000,0,'NONE',''))
                wav.writeframes(bytes(48000))
            out=buf.getvalue()
        else:
            assert self.path=='/asr' and self.headers.get('Authorization')=='Bearer ASR-test-only'
            assert b'RIFF' in body
            out=json.dumps({'text':'这是智能助手，明天开会。'}).encode()
        seen.append(self.path)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(out)

server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}'
with tempfile.TemporaryDirectory() as tmp,run(sys.argv[1] if len(sys.argv)>1 else '',tmp) as api,sync_playwright() as pw:
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1440,'height':940})
    p.set_default_timeout(9500)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(api.base)
    p.get_by_text('跳过引导',exact=True).first.click()
    def action(name):p.locator(f'[data-action="{name}"]:visible').first.click()
    def field(name):return p.locator(f'#config [name="{name}"]')
    p.locator('#navigation [data-action=settings]').click()
    for i,tab in enumerate([1,1,0,0]):
        p.locator('.choices28 button').nth(i).click()
        assert p.locator(f'#config [data-tab="{tab}"]').is_visible()
        p.locator('.steps30 button').nth(1).click()
    p.locator('.configTabs [data-id="1"]').click()
    assert not field('farGain').is_checked()
    field('farGain').check()
    for prefix,path in [('audio','asr'),('tts','tts')]:
        for option in ['volc','volcplan']:
            p.select_option('#'+prefix+'Service',option)
            address=field(prefix+'URL').input_value()
            assert address.startswith('wss://openspeech.bytedance.com/api/v3/') and ('/plan/' in address)==(option=='volcplan')
            assert field(prefix+'AppId').input_value()==''
        p.select_option('#'+prefix+'Service','aliyun')
        assert field(prefix+'URL').input_value().startswith('wss://')
        if prefix=='audio':field('fileModel').select_option('fun-asr')
        if prefix=='tts':
            assert field('ttsVoice').input_value()=='longanyang'
            assert field('ttsModel').input_value()=='cosyvoice-v3-flash'
            def preview(route):
                assert route.request.post_data_json['stream'] is True
                route.fulfill(status=200,content_type='audio/pcm',body=bytes(7200))
            p.route('**/api/tts/test',preview)
            action('ttsTest')
            expect(p.locator('#ttsResult')).to_contain_text('试听完成')
            p.unroute('**/api/tts/test',preview)
        else:
            field('cloudReview').check()
            field('cloudDictation').check()
        p.select_option('#'+prefix+'Service','openai')
        if prefix=='audio':
            assert not field('cloudReview').is_checked() and not field('cloudDictation').is_checked()
        field(prefix+'URL').fill(url+'/'+path)
        field(prefix+'Token').fill(path.upper()+'-test-only')
    field('audioConsent').check()
    for path,name in [('audio/test','audioTest'),('tts/test','ttsTest'),('settings/save','saveConfig')]:
        with p.expect_response('**/api/'+path) as resp:action(name)
        assert resp.value.ok,resp.value.text()
        if name=='audioTest':
            expect(p.locator('#audioResult')).to_contain_text('静音不能验证')
            buf=io.BytesIO()
            with wave.open(buf,'wb') as wav:
                wav.setparams((1,2,16000,0,'NONE',''))
                wav.writeframes(b'\\x00\\x10\\x00\\xf0'*8000)
            p.locator('#probeClip').set_input_files(dict(name='check.wav',mimeType='audio/wav',buffer=buf.getvalue()))
            expect(p.locator('#audioResult')).to_contain_text('重新测试')
            action('audioTest')
            expect(p.locator('#audioResult')).to_contain_text('识别结果')
            field('audioModel').fill('')
            expect(p.locator('#audioResult')).to_contain_text('请填写')
            field('audioModel').fill('whisper-1')
        if name=='ttsTest':expect(p.locator('#ttsSample')).to_be_visible()
    state=api('state')
    assert state['settings']['fileModel']=='fun-asr'
    assert state['settings']['farGain'] is True
    assert state['audioReady'] and state['settings']['cloudTTS'] and '-test-only' not in str(state)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as pool:
        replies=list(pool.map(api,['assistant','devices']*5))
        assert all(reply['cloudTTS'] for reply in replies[::2])
    response=p.evaluate("""async()=>{const r=await fetch('/api/assistant',{method:'POST',headers:{'X-Session':document.querySelector('meta[name=session]').content,'Content-Type':'application/json'},body:JSON.stringify({op:'sample',answer:'明天开会。'})});return [r.status,r.headers.get('X-Preview'),(await r.blob()).size]}""")
    assert response[0]==200 and response[1] and response[2]>40000,response
    assert not errors and seen==['/asr','/asr','/tts','/tts','/asr'],(errors,seen)
    print('PASS bundled VAD, no local ASR or personal sample, separate credentials, test + saved cloud synthesis and recognition',seen)
    b.close()
server.shutdown()
server.server_close()
