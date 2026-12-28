"""Opt-in: read public material into a disposable desktop profile."""
from upgrade_local import run,root
from playwright.sync_api import sync_playwright,expect
import tempfile,sys,time
with tempfile.TemporaryDirectory(dir=root/'test-output') as data,run(sys.argv[1] if len(sys.argv)>1 else '',data,root/'models') as api,sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True,args=['--mute-audio'])
    page=browser.new_page(viewport={'width':1366,'height':920})
    page.set_default_timeout(10000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(api.base)
    page.get_by_text('跳过引导',exact=True).first.click()
    page.locator('#navigation [data-action=video]').click()
    v=page.locator('.videoNotes')
    def click(name):v.get_by_text(name,exact=True).first.click()
    click('导入视频')
    u=v.get_by_label('视频链接')
    u.fill('BV1Nr4y1P7Pt')
    click('选择分 P')
    expect(v.locator('.vqueue label')).to_have_count(39,timeout=25000)
    v.locator('.vqueue label').nth(1).click()
    assert v.locator('.vqueue input:checked').count()==2
    u.fill('https://www.douyin.com/video/7110584668235320609')
    click('自动导入')
    for _ in range(150):
        entries=api('video/import',{'action':'jobs'})
        if entries and entries[-1].get('done'):break
        time.sleep(1)
    print(entries,flush=True)
    assert entries[-1].get('video')
    record=api('video',{'action':'read','id':entries[-1]['video']})
    assert record['decoded']>240 and record['cues'][-1]['end']>230
    click('打开')
    v.locator('.vtabs button').last.click()
    expect(v.locator('.branchMap details')).to_have_count(len(record['digest']['chapters']))
    click('摘录分支')
    click('保存并打开')
    page.locator('[data-action=noteMap18]').click()
    expect(page.locator('dialog[open] .branchMap')).to_be_visible()
    page.keyboard.press('Escape')
    page.locator('[data-action=cue18]').last.click()
    expect(v.locator('.vpoint.vactive')).to_be_visible()
    assert not errors,errors
    print('PASS parts, full speech, map, note, timestamp',flush=True)
    browser.close()
