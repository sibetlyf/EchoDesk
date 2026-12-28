"""Exercise the production renderer with an isolated, deterministic model endpoint."""
import os,sys,tempfile,threading,subprocess,time,re,json,requests
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
class Planning(BaseHTTPRequestHandler):
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if '设计交互会议界面' in data['messages'][0]['content']:
            row=json.loads(data['messages'][-1]['content'])['lines'][0][0]
            reply=json.dumps(dict(type='Column',children=[dict(type='Text',title='发版核对'),row,dict(type='Divider'),dict(type='TextField',title='下一步'),dict(type='CheckBox',title='已审核'),dict(type='Slider',title='进度'),dict(type='DateTimeInput',title='复核日期'),dict(type='ChoicePicker',title='发布意见',options=['待补充','同意发布'])]),ensure_ascii=False)
        else:reply='[1]'
        self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
        self.wfile.write(json.dumps(dict(choices=[dict(message=dict(content=reply))])).encode())
server=HTTPServer(('127.0.0.1',0),Planning)
threading.Thread(target=server.serve_forever,daemon=True).start()
base='http://127.0.0.1:19878'
def wait(fn):
    for _ in range(75):
        try:
            if v:=fn():return v
        except requests.ConnectionError:pass
        time.sleep(.2)
    raise AssertionError('no result')
try:
 with tempfile.TemporaryDirectory() as tmp:
    cmd=[str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 else [str(root/'.venv/Scripts/python.exe'),'app.py']
    proc=subprocess.Popen(cmd+['--headless'],cwd=root,env=dict(os.environ,MEETING_DATA=tmp,ECHO_MODEL_DIR=tmp,MEETING_PORT='19878'),creationflags=subprocess.CREATE_NO_WINDOW,stderr=subprocess.DEVNULL)
    try:
        token=re.search('name="session" content="([^"]+)"',wait(lambda:requests.get(base,timeout=2)).text)[1]
        def api(url,d=None):
            resp=requests.request('POST' if d else 'GET',base+'/api/'+url,json=d,headers={'X-Session':token})
            assert resp.ok,resp.text[:125]
            return resp.json()
        api('settings/save',dict(provider='compatible',model='fixture-model',endpoint='http://127.0.0.1:'+str(server.server_port)))
        requests.post(base+'/api/meeting',data={'mode':'text','title':'接口测试','text':'张三：周五发布。'},headers={'X-Session':token}).raise_for_status()
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel='msedge',headless=True)
            p=b.new_page(viewport={'width':1350,'height':980});p.set_default_timeout(6000)
            p.on('pageerror',lambda e:print('ERROR',str(e)[:200]))
            p.goto(base);p.locator('#toolbar [data-action=canvas]').click()
            z=p.locator('#composition')
            z.locator('input').first.wait_for()
            p.locator('#intent').fill('生成发布复核清单，含确认勾选、下一步和评分')
            p.locator('#dialog [data-action=makeCanvas]').first.click()
            p.wait_for_timeout(650)
            print(p.locator('#dialog').inner_text()[:345],flush=True)
            print(z.locator('input').evaluate_all("xs=>xs.map(x=>x.type)"),flush=True)
            z.locator('input').nth(1).fill('核对部署')
            z.locator('input[type=checkbox]').first.check()
            z.locator('input[type=range]').press('ArrowRight')
            z.locator('input[type=date]').fill('2027-03-15')
            z.locator('input[type=radio]').last.check()
            p.screenshot(path='test-output/form12.png')
            z.get_by_text('将填写结果保存到私人笔记',exact=True).click()
            note=wait(lambda:next((n for n in api('state')['notes'] if '核对部署' in n['body']),None))
            print(note['body'][:140],flush=True)
            assert all(v in note['body'] for v in ('已审核 · 是','复核日期 · 2027-03-15','发布意见 · 同意发布'))
            z.locator('input').nth(1).fill('复查剩余部署')
            z.get_by_text('将填写结果保存到私人笔记',exact=True).click()
            note2=wait(lambda:next((n for n in api('state')['notes'] if '复查剩余部署' in n['body']),None))
            assert note2['id']==note['id'] and note2['version']==2
            print('A2UI FORM PASS')
            b.close()
    finally:proc.terminate();proc.wait(timeout=6)
finally:server.shutdown();server.server_close()
