"""Real bundled Qwen + installed application + Edge. Add another finalized line while it thinks."""
import os,sys,time,socket,tempfile,re
from pathlib import Path
from playwright.sync_api import sync_playwright
from upgrade_local import run
root=Path(__file__).resolve().parents[1]
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    os.environ['ECHO_MODEL_PORT']=str(sock.getsockname()[1])
with tempfile.TemporaryDirectory() as data,run(sys.argv[1],data,root/'models') as api,sync_playwright() as pw:
    api('settings/save',dict(provider='bundled',archive=False))
    mid=api('join',dict(title='发布评审',url=''))['id']
    def speak(text):api('room/'+mid+'/line',dict(text=text))
    for t in ['陈可：星河测试进度目前完成百分之七十。','周宁：上线风险是周五之前还没收到测试机。','吴芳：我负责周四提交回归报告。']:speak(t)
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1440,'height':940})
    p.set_default_timeout(20000)
    p.goto(api.base)
    p.locator('#toolbar [data-action=canvas]').click()
    z=p.locator('#composition')
    z.locator('input').first.wait_for()
    p.locator('#intent').fill('为这三条发言设计发布核对清单，需要下一步文本输入框、是否通过复选框和评分滑块')
    t=time.monotonic()
    with p.expect_request('**/api/canvas'):
        p.locator('#dialog [data-action=makeCanvas]').first.click()
    p.wait_for_timeout(360)
    speak('周宁：另一项议题转到下午讨论。')
    p.locator('#canvasHint').filter(has_text=re.compile('条入图|更改')).wait_for(timeout=100000)
    message=p.locator('#canvasHint').inner_text()
    print(message,round(time.monotonic()-t,2),flush=True)
    assert 'qwen2.5:1.5b' in message and '新增 1 条' in message,message
    z.locator('input[type=text]').nth(1).fill('核对测试机到货时间')
    z.locator('input[type=checkbox]').check()
    z.locator('input[type=range]').press('ArrowRight')
    p.screenshot(path='test-output/bundled141.png')
    z.get_by_text('将填写结果保存到私人笔记',exact=True).click()
    p.locator('#canvasHint').filter(has_text='已保存').wait_for()
    body=next(x['body'] for x in api('state')['notes'] if x['meeting']==mid)
    assert '下一步 · 核对测试机到货时间' in body and '是否通过 · 是' in body and '评分 · 1' in body,body
    print('PASS installed local inference, concurrent speech, live A2UI form and private note')
    b.close()
