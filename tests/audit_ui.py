"""Run against the desktop build or a development service with disposable data."""
from pathlib import Path
import sys,tempfile
from upgrade_local import run,root
from playwright.sync_api import sync_playwright,expect

with tempfile.TemporaryDirectory() as tmp,run(sys.argv[1] if len(sys.argv)>1 else '',tmp,root/'models') as api,sync_playwright() as pw:
    api('settings/save',dict(provider='rules',autoTasks=True,asr='sensevoice'))
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1366,'height':880})
    p.set_default_timeout(6500)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(api.base)
    p.get_by_text('跳过引导',exact=True).first.click()
    def action(name):p.locator(f'[data-action="{name}"]:visible').first.click()
    action('offline')
    p.locator('#manual').fill('陈可：我负责提交星河方案。\n陈可：明天下午三点开星河评审会。')
    action('append')
    p.locator('#signalNotice button').wait_for()
    for i in range(2):
        action('mode30')
        assert p.locator('body').evaluate("el=>el.classList.contains('simple30')")==bool(1-i)
        action('audit30')
        expect(p.locator('#audit30')).to_contain_text('星河')
        for k in ['事项','记忆','术语','执行历史','召回','审核']:
            p.locator(f'[data-review=tab][value="{k}"]').click()
        if not i:
            p.locator('[data-review=undoAuto]').click()
            expect(p.locator('[data-review=undoAuto]')).to_have_count(0)
        p.locator('[data-review=review]').click()
        expect(p.locator('#audit30')).to_contain_text('确认 0 项')
        assert len(api('calendar')['events'])==1
        action('close')
    if len(sys.argv)>2:
        action('clip30')
        p.locator('#clipFile30').set_input_files(sys.argv[2])
        p.locator('#try30').click()
        expect(p.locator('#write30')).to_be_enabled(timeout=20000)
        assert '研究' in p.locator('#clipText30').input_value()
        p.locator('#who30').fill('测试人')
        p.locator('#write30').click()
        expect(p.locator('#dialog')).not_to_be_visible()
    room=api('state')['meetings'][0]['id']
    saved=api('chapters',dict(kind='meeting',id=room))
    assert saved['chapters'] and saved['sources']
    assert saved==api('chapters',dict(kind='meeting',id=room))
    action('agentFlow')
    p.locator('#agentGoal').fill('查找星河方案和任务进度')
    action('agentStart')
    expect(p.locator('.agentStep').first).to_contain_text('DSH',timeout=18000)
    action('close')
    assert not errors,errors
    print('PASS audit, filters, undo, replay, both modes, clip:',len(sys.argv)>2)
    b.close()
