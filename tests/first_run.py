"""Onboarding, app state isolation and in-context navigation with real Edge."""
from pathlib import Path
import tempfile,subprocess,requests,socket,sys,os,time,re
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
exe=[str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 else [str(root/'.venv/Scripts/python.exe'),'-X','utf8','app.py']
def wait(fn,seconds=20):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            x=fn()
            if x:return x
        except requests.ConnectionError:pass
        time.sleep(.15)
    raise AssertionError('timeout')
with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    base='http://127.0.0.1:'+str(port)
    proc=subprocess.Popen(exe+['--headless'],cwd=root,env=dict(os.environ,MEETING_DATA=tmp,MEETING_PORT=str(port),
        ECHO_MODEL_DIR=str(Path(tmp)/'empty')),creationflags=subprocess.CREATE_NO_WINDOW,stderr=open(root/'tests/firstserver.log','w'))
    try:
        token=re.search('name="session" content="([^"]+)"',wait(lambda:requests.get(base,timeout=2)).text)[1]
        def api(url,body=None):
            r=requests.request('POST' if body is not None else 'GET',base+'/api/'+url,json=body,headers={'X-Session':token},timeout=10)
            assert r.ok,r.text[:120]
            return r.json()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            p=browser.new_page(viewport={'width':1440,'height':940})
            p.set_default_timeout(7500)
            errors=[]
            p.on("pageerror",lambda e:errors.append(str(e)))
            def snap(name):
                p.wait_for_timeout(400);p.screenshot(path='test-output/'+name+'.png')
            def click(s):p.locator(s).first.click()
            def action(a):click('[data-action="'+a+'"]:visible')
            def label(s):p.get_by_text(s,exact=True).first.click()
            def go(k):click('#navigation [data-action="'+k+'"]')
            try:
                p.goto(base)
                p.locator('.tourInvite').wait_for()
                snap('welcome14')
                for w in [1024,1280,1920]:
                    p.set_viewport_size(dict(width=w,height=840))
                    p.wait_for_timeout(180)
                    assert p.evaluate('document.body.scrollWidth<=innerWidth+2')
                label('跳过引导')
                p.locator('.replay14').wait_for()
                p.reload();p.locator('.replay14').wait_for()
                assert not api('state')['welcome']
                label('新手体验')
                label('模拟开始记录')
                assert p.locator('.tourLine').count()==4
                p.get_by_role('button',name='上一步',exact=True).click()
                label('模拟开始记录');label('看看会议联动')
                p.set_viewport_size(dict(width=1280,height=800))
                p.locator('.tourPick').filter(has_text='工作台').click()
                assert '100%' in p.locator('.tourFrame').inner_text()
                p.locator('.tourPick').filter(has_text='知识库').click()
                assert '30 位' in p.locator('.tourEvidence').inner_text()
                snap('example14')
                label('生成示例纪要')
                assert '70%' in p.locator('.tour14 table').inner_text()
                label('完成体验');p.locator('.replay14').wait_for()
                assert all(not api('state')[key] for key in ('meetings','items','notes','signals','reports','shared'))
                assert not api('calendar')['events']
                assert not api('knowledge')['items']
                go('settings')
                click('[data-action=configTab][data-id="2"]')
                p.locator('[name=template]').fill('')
                action('useProject18')
                p.locator('[name=recall]').check()
                action('preview18')
                p.locator('#officePreview table').first.wait_for()
                preview=p.locator('#officePreview').inner_text()
                assert '70%' in preview and '历史参考' in preview and '30 位用户' in preview,preview
                assert p.locator('#officePreview table').first.locator('tbody tr').count()==1
                snap('template18')
                action('close')
                assert not api('state')['meetings'] and not api('state')['notes']
                go('hub')
                print('PREVIEW PASS progress, historical reference, no writes',flush=True)
                print('TOUR PASS skip, reload, replay, steps, no writes',flush=True)
                api('settings/save',dict(provider='rules',format='custom',template='## 行动项\n| 任务 | 负责人 | 截止 | 进度 | 调整 | 依据 |\n## 项目进度\n负责人 | 完成率 | 依据\n--- | ---: | ---\n## 历史参考\n| 会议 | 原文 | 依据 |'))
                def meeting(title,text):
                    go('hub');action('new')
                    p.locator('#mode').select_option('text')
                    p.locator('#create input[name=title]').fill(title)
                    p.locator('textarea[name=text]').fill(text)
                    action('create')
                    p.locator('#meeting-header').wait_for()
                    key=api('state')['meetings'][0]['id']
                    wait(lambda:any(r['mid']==key and r['phase']=='已整理' for r in api('state')['reports']))
                    return key
                prev=meeting('上周例会','陈可：我负责周五提交星河测试报告。')
                mid=meeting('本周复盘','陈可：星河测试报告目前进度百分之七十。\n方圆：星河测试报告改由周宁负责，截止日期改到下周三。')
                def report():
                    return next(r['body'] for r in api('state')['reports'] if r['mid']==mid)
                assert '70%' in report() and '待核对' in report(),report()
                original=next(n for n in api('state')['notes'] if n['meeting']==mid)
                api('notes',dict(original,body='我自己的修改'))
                action('canvas')
                p.locator('#composition').get_by_text('核对调整',exact=True).first.click()
                p.locator('#change14').wait_for()
                details=p.locator('#change14').inner_text()
                assert '周宁' in details and '陈可' in details
                snap('handoff14')
                action('applyTask14')
                wait(lambda:'周宁 | 下周三 | 70%' in report())
                assert '陈可 | 70%' in report() and '上周例会' in report(),report()
                assert next(n['body'] for n in api('state')['notes'] if n['meeting']==mid)=='我自己的修改'
                prior=next(r for r in api('state')['reports'] if r['mid']==prev)
                assert '陈可 | 周五' in prior['body']
                go('board')
                action('trail14');p.locator('.taskTrail14').wait_for()
                events=p.locator('.taskTrail14')
                assert '上周例会' in events.inner_text() and '本周复盘' in events.inner_text() and '70%' in events.inner_text()
                snap('history14')
                p.locator('.taskTrail14').get_by_text('定位发言').first.click()
                p.locator('#lines .focus').filter(has_text='我负责周五').wait_for()
                assert len([x for x in api('state')['items'] if x['kind']=='待办'])==1
                print('HANDOFF PASS A2UI, cross-meeting timeline, updated report, kept edited note and earlier snapshot',flush=True)
                assert not errors,errors
            except Exception:
                print('errors',errors)
                snap('first-failure')
                raise
            finally:browser.close()
    finally:
        proc.terminate();proc.wait(timeout=10);time.sleep(.55)
