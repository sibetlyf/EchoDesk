"""Capture the shipped desktop UI with disposable local-only fixtures."""
import os, re, socket, sys, time, tempfile, subprocess, json
from pathlib import Path
from datetime import datetime, timedelta
import requests
from playwright.sync_api import sync_playwright
here=Path(__file__).resolve().parent
root=here.parent
out=here/'assets';out.mkdir(exist_ok=True)
prog=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root/'release/verified-57bf2e66/EchoDesk.exe'
with tempfile.TemporaryDirectory(dir=here/'work') as tmp:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    base='http://127.0.0.1:'+str(port)
    proc=subprocess.Popen([str(prog),'--headless'],cwd=root,env=dict(os.environ,MEETING_PORT=str(port),MEETING_DATA=tmp,ECHO_MODEL_DIR=str(root/'models')),creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(80):
            try:
                token=re.search('name="session" content="([^"]+)"',requests.get(base,timeout=1).text)[1]
                break
            except requests.ConnectionError:time.sleep(.2)
        def api(name,body=None,form=None):
            r=requests.request('POST' if body or form else 'GET',base+'/api/'+name,json=body,data=form,headers={'X-Session':token},timeout=9)
            assert r.ok,r.text[:110]
            return r.json()
        api('settings/save',dict(provider='rules',model='',format='custom',template='## 任务分工\n| 负责人 | 任务 | 截止日期 |\n| --- | --- | --- |\n## 会议决策\n## 风险与未决'))
        doc=api('notes',dict(title='星河交付方案',body='## 首批交付\n\n优先验证离线模式，附上测试报告后提交评审。'))
        api('knowledge',dict(id=doc['id'],share=True))
        for name,lines in [
            ('春季发布会 · 视觉评审','林川：我负责周二交付主视觉。\n周宁：我负责周四提交预告片。\n林川：决定采用蓝色星轨方案。'),
            ('桌面端 · 体验走查','周宁：我负责周三整理用户反馈。\n陈可：我负责周五提交优化清单。\n林川：决定优先优化首页。'),
            ('渠道合作 · 双周例会','林川：我负责周五整理合作名单。\n陈可：我负责明天提交渠道计划。\n周宁：决定先开放线上预约。')]:
            api('meeting',form=dict(mode='text',title=name,text=lines))
            time.sleep(.25)
        for ix,task in enumerate(x for x in api('state')['items'] if x['kind']=='待办'):
            if ix in [0,2,3,5]:api('item/'+str(task['id']),dict(task,state='已完成'))
        now=datetime.now()
        for hour,name in [(11,'星河交付周会'),(14,'原型评审'),(17,'体验设计分享')]:
            at=now.replace(hour=hour,minute=30,second=0)
            if at>now+timedelta(minutes=10):api('calendar',dict(platform='local',title=name,due=at.isoformat(timespec='seconds')))
        bounds={}
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel='msedge',headless=True)
            p=b.new_page(viewport={'width':1440,'height':962},device_scale_factor=2)
            p.set_default_timeout(9000)
            p.on('pageerror',lambda e:print('page error',str(e)[:128]))
            p.goto(base)
            def click(sel):p.locator(sel).first.click()
            def action(k):click('[data-action="'+k+'"]:visible')
            def go(k):click('#navigation [data-action="'+k+'"]')
            def snap(name,sels=[]):
                p.mouse.move(15,5)
                p.wait_for_timeout(720)
                for sel in sels:
                    for i,v in enumerate(p.locator(sel).all()):
                        if v.is_visible():
                            rect=v.bounding_box();bounds[name+'|'+sel+'|'+str(i)]={k:round(v,2) for k,v in rect.items()}
                p.screenshot(path=out/(name+'.png'))
                print(name,flush=True)
            p.locator('.t-canvas').first.wait_for()
            snap('home',['.launch11 button','.logo em','.tile11'])
            click('.launch11 [data-action=detect]')
            p.locator('.rule').first.wait_for()
            snap('detect',['#dialog','.rule'])
            action('close')
            mid=api('join',dict(url='',title='星河交付周会'))['id']
            for i,s in enumerate(['陈可：我负责周五提交星河测试报告。','周宁：明天我来整理用户反馈。','陈可：参考之前的《星河交付方案》，星河测试报告目前进度百分之七十。','林川：明天下午三点开星河评审会。','周宁：决定优先验证离线模式。']):
                api('room/'+mid+'/line',dict(text=s))
            p.reload();p.locator('.t-canvas').first.wait_for()
            click('.memo11[data-id="'+mid+'"]')
            p.locator('#manual').wait_for()
            p.locator('.line').last.scroll_into_view_if_needed()
            p.wait_for_timeout(1200)
            snap('room',['#signalNotice button','.line','.line b','.line p','#lines'])
            action('allSignals')
            snap('linked',['#dialog','.routeCard','.routeCard button','.routeTabs13 button'])
            p.get_by_text('打开文档',exact=True).first.click()
            p.locator('#note').wait_for()
            snap('note',['#editor','#note'])
            go('hub');click('.memo11[data-id="'+mid+'"]')
            p.locator('#manual').wait_for()
            action('stop')
            p.locator('#summary11 table').first.wait_for(timeout=16000)
            p.locator('#summary11').first.scroll_into_view_if_needed()
            snap('report',['#summary11','#summary11 table','#summary11 h2','#summary11 tr'])
            go('board')
            click('[data-action="filter"][data-id="待办"]')
            snap('board',['#legacy article','#legacy article button'])
            go('hub')
            snap('home2',['.tile11','.t-tasks','.progress11','.job11'])
            if now.weekday()!=6:p.locator('.week11 button').nth(now.weekday()+1).click(timeout=2400)
            snap('calendar',['.t-agenda','.event11','.week11 button'])
            p.locator('.job11').filter(has_text='明天我来整理').first.locator('button').first.click()
            p.wait_for_timeout(420)
            snap('done',['.t-tasks','.progress11','.job11'])
            b.close()
    finally:
        if 'bounds' in locals():(out/'bounds.json').write_text(json.dumps(bounds,ensure_ascii=False,indent=1),'utf8')
        proc.terminate();proc.wait(timeout=10)
        time.sleep(.7)
