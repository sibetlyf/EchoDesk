from upgrade_local import root,run
from playwright.sync_api import sync_playwright,expect
import sys,tempfile,time
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp,run(sys.argv[1] if len(sys.argv)>1 else '',tmp) as api,sync_playwright() as pw:
    api('settings/save',dict(provider='rules',readingCopy=True,reviewAudio=True,agent=True,recall=True))
    def wait(check):
        for _ in range(150):
            if check():return
            time.sleep(.1)
        raise AssertionError('timeout')
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1440,'height':940})
    p.set_default_timeout(13000)
    p.goto(api.base)
    p.get_by_text('跳过引导',exact=True).first.click()
    if len(sys.argv)>2:
        p.locator('#navigation [data-action=settings]').click()
        p.locator('.configTabs [data-id="3"]').click()
        p.locator('input[accept=".bz2"]').set_input_files(sys.argv[2])
        wait(lambda:api('models/punctuation')['ready'])
    mid=api('join',dict(title='试验计划',url=''))['id']
    api('room/'+mid+'/line',dict(text='林可：呃，我们今天先讨论新款手机的目标用户明天再确定交付时间'))
    original=api('state?id='+mid)['lines'][0]['text']
    api('meeting/'+mid+'/stop',{})
    wait(lambda:api('review/'+mid)['readable'])
    p.reload()
    p.locator('#navigation [data-action=hub]').click()
    p.locator(f'[data-action=meeting][data-id="{mid}"]').first.click()
    p.locator('[data-action=review12]').first.click()
    expect(p.locator('#readLines')).to_contain_text('目标用户')
    expect(p.locator('#readModes')).to_contain_text('中文可读稿')
    p.locator('#readModes button').filter(has_text='当前逐字稿').click()
    expect(p.locator('#readLines')).to_contain_text(original)
    p.locator('[data-action=reading23]').click()
    wait(lambda:api('review/'+mid)['readingPhase']=='已更新')
    assert api('state?id='+mid)['lines'][0]['text']==original
    print('Reading copy, source preservation, rerun PASS')
    b.close()
