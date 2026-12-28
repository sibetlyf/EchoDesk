from pathlib import Path
from playwright.sync_api import sync_playwright
import os,sys,tempfile,subprocess,time,requests,json,traceback
root=Path(__file__).resolve().parents[1]
out=root/'test-output';out.mkdir(exist_ok=True)
base='http://127.0.0.1:19875'
with tempfile.TemporaryDirectory() as f:
 cmd=[sys.argv[1],'--headless'] if len(sys.argv)>1 else [str(root/'.venv/Scripts/python.exe'),'-X','utf8','app.py','--headless']
 proc=subprocess.Popen(cmd,env=dict(os.environ,ECHO_MODEL_DIR=str(Path(__file__).resolve().parents[1]/"models"),MEETING_PORT='19875',MEETING_DATA=f),cwd=root,stdout=subprocess.DEVNULL,stderr=open(out/'server.log','w',encoding='utf8'),creationflags=subprocess.CREATE_NO_WINDOW)
 try:
  for i in range(100):
   try:
    if requests.get(base,timeout=.7).ok:break
   except Exception:time.sleep(.3)
  with sync_playwright() as pw:
   b=pw.chromium.launch(channel='msedge',headless=True)
   p=b.new_page(viewport={'width':1440,'height':940})
   p.set_default_timeout(5000)
   problems=[]
   p.on('pageerror',lambda e:(problems.append(str(e)),print('ERROR',str(e)[:160],flush=True)))
   p.on('response',lambda r:print('HTTP',r.url,r.status,flush=True) if r.status>=400 else None)
   p.on('console',lambda m:print(m.text[:180]) if m.type=='error' else None)
   p.goto(base)
   p.get_by_text('跳过引导',exact=True).first.click()
   def c(sel):p.locator(sel).first.click()
   def action(x):c('[data-action="'+x+'"]')
   def go(x):c('#navigation [data-action="'+x+'"]')
   def btn(label):p.get_by_role('button',name=label,exact=True).first.click()
   def snap(name):p.wait_for_timeout(420);p.screenshot(path=str(out/(name+'.png')))
   def grid():return p.evaluate("""()=>Object.fromEntries([...document.querySelectorAll('.grid-stack-item')].map(e=>[e.dataset.key,['x','y','w','h'].map(k=>e.gridstackNode[k])]))""")
   def drag(sel,dx,dy):
    n=p.locator(sel).first
    n.scroll_into_view_if_needed();r=n.bounding_box();x=r['x']+r['width']/2;y=r['y']+r['height']/2
    p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+9,y+6,steps=4);p.wait_for_timeout(180)
    p.mouse.move(x+dx,y+dy,steps=25);p.wait_for_timeout(250);p.mouse.up();p.wait_for_timeout(500)
   try:
    p.locator('.grid-stack .tile11').first.wait_for()
    snap('fresh')
    print('home',grid(),flush=True)
    action('joinDialog');p.locator('#roomLink').fill('不是会议链接');action('join')
    p.wait_for_timeout(250);assert p.locator('#message').inner_text()
    action('close')
    action('detect');p.locator('.rule').first.wait_for();snap('detect')
    action('chooseApp');p.locator('#processList .rule').first.wait_for()
    p.locator('#processFind').fill('python')
    assert p.locator('#processList .rule strong').first.inner_text().lower()=='python.exe'
    c('#processList .rule:visible [data-action=rule]')
    assert 'python.exe' in p.locator('#rule11 small').first.inner_text().lower()
    action('saveRule')
    p.locator('.rule [data-action=delRule]').first.wait_for()
    p.wait_for_timeout(4400)
    c('#dialog [data-action=detect]')
    p.locator('#dialog .rule').filter(has_text='仅后台驻留').first.wait_for()
    action('delRule');p.locator('.rule [data-action=delRule]').first.wait_for(state='detached')
    action('close')
    print('process trigger PASS',flush=True)
    for i in [1,2]:
     action('new');p.locator('#mode').select_option('text');p.locator('#create input[name=title]').fill('产品周会 '+str(i))
     p.locator('textarea[name=text]').fill('陈可：本周决定桌面端优先发布。\n周宁：我负责周五提交报价单给采购。\n林川：风险是授权中断，需要复查。')
     action('create');p.locator('#meeting-header').wait_for()
     go('hub')
    p.wait_for_timeout(500);snap('dashboard')
    layout=grid();record=next(x for x in layout if len(x)==33)
    drag('[data-key="'+record+'"] .grip11',0,-285)
    mixed=grid()
    print('drag',layout,mixed,flush=True);assert mixed[record][1]<layout[record][1]
    drag('[data-key=tasks] .ui-resizable-se',-84,76)
    resized=grid();print('resize',resized,flush=True)
    assert mixed['tasks'][2:]!=resized['tasks'][2:]
    p.reload();p.locator('.grip11').first.wait_for();p.wait_for_timeout(520)
    assert grid()==resized,(grid(),resized)
    snap('mixed')
    c('[data-key=tasks] [aria-label="移出首页"]');assert 'tasks' not in grid()
    btn('撤销');assert 'tasks' in grid()
    btn('添加卡片');c('[data-tile=agent]');c('[data-tile=pad]');btn('完成')
    assert 'agent' in grid() and 'pad' in grid()
    c('[data-key=pad] [aria-label="收起"]');assert grid()['pad'][3]==4
    c('[data-key=pad] [aria-label="展开"]')
    btn('整理布局');c('[data-key=canvas] [aria-label="调整尺寸"]')
    p.locator('.picker11 [name=w]').fill('6');btn('应用尺寸')
    assert grid()['canvas'][2]==6
    btn('恢复默认布局');btn('完成整理')
    print('grid PASS',flush=True)
    c('.t-canvas [data-action=canvas]');p.locator('#composition article').first.wait_for(timeout=65000)
    p.locator('#bubblePlace').select_option('top');snap('canvas')
    p.locator('#composition').get_by_text('转待办',exact=True).first.click(timeout=8000);p.wait_for_timeout(300);assert '待办' in p.locator('#canvasHint').inner_text()
    action('close')
    go('board');p.locator('[data-action=edit]').first.wait_for()
    go('notes');go('settings')
    c('[data-action=configTab][data-id="2"]')
    p.locator('[name=template]').fill('输出 Markdown 表格，列出决策和风险。')
    action('saveConfig');p.get_by_text('配置已保存',exact=True).first.wait_for()
    snap('config')
    go('voice');action('enroll')
    p.get_by_text('请自然朗读',exact=False).first.wait_for()
    action('close');go('library');go('hub')
    action('calendar')
    from datetime import datetime,timedelta
    p.locator('#schedule [name=title]').fill('端到端线下验证')
    p.locator('#schedule [name=due]').fill((datetime.now()+timedelta(minutes=35)).isoformat(timespec='seconds'))
    p.locator('#schedule [name=platform]').select_option('local')
    action('schedule')
    p.locator('#events [data-action=joinEvent]').first.wait_for()
    action('joinEvent')
    p.locator('#manual').fill('陈可：我负责下周三提交桌面验收报告。')
    action('append')
    p.locator('#lines').get_by_text('我负责下周三提交桌面验收报告。',exact=False).first.wait_for()
    snap('room')
    action('stop')
    p.locator('#summary11 table').first.wait_for(timeout=85000)
    snap('report')
    assert '下个月' not in p.locator('#summary11').inner_text()
    with p.expect_download() as download:action('export')
    dest=out/'meeting.md'
    download.value.save_as(str(dest))
    assert '陈可' in dest.read_text('utf-8') and '行动项' in dest.read_text('utf-8')
    action('back11');p.locator('#schedule').wait_for()
    go('hub')
    p.locator('.memo11 table').first.wait_for()
    print('schedule -> join -> minutes -> table -> back PASS',flush=True)
    for w in [1024,1440,1920]:
     p.set_viewport_size({'width':w,'height':875});p.wait_for_timeout(500)
     assert p.evaluate("document.body.scrollWidth <= innerWidth+2")
     if w==1024:snap('compact')
    action('day11');snap('day')
    assert not problems,problems
    print('UI PASS',flush=True)
   except Exception:
    snap('fail');raise
   finally:b.close()
 finally:
  proc.terminate();proc.wait(timeout=6)

