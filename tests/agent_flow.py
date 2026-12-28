"""UI tests with loopback only except the optional real SenseVoice download."""
import tempfile,time,sys,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from upgrade_local import run,root

with tempfile.TemporaryDirectory() as tmp,run(sys.argv[1] if len(sys.argv)>1 else '',tmp) as api,sync_playwright() as pw:
    def wait(fn):
        for _ in range(900 if '--speech' in sys.argv else 120):
            if fn():return
            time.sleep(.25)
        raise AssertionError('timeout')
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1440,'height':938})
    p.set_default_timeout(8500)
    errors=[]
    p.on('pageerror',lambda err:errors.append(str(err)))
    def click(a):p.locator(f'[data-action="{a}"]:visible').first.click()
    def tab(i):p.locator(f'.configTabs [data-id="{i}"]').click()
    p.goto(api.base)
    p.get_by_text('跳过引导',exact=True).first.click()
    p.locator('#navigation [data-action=settings]').click()
    expect(p.locator('#provider')).to_be_visible()
    tab(1)
    expect(p.locator('#audioService')).to_be_visible()
    expect(p.locator('#provider')).not_to_be_visible()
    expect(p.locator('#config [name=mic]')).to_have_value('default')
    tab(3)
    expect(p.locator('#packs12 .rule').first).to_be_visible()
    p.select_option('#speechSource12','china')
    p.screenshot(path='test-output/model-library20.png')
    assert not p.locator('[data-action=download12][data-id=vad]').count()
    if '--speech' in sys.argv:
        pack='speech'
        with p.expect_response(lambda r:r.url.endswith('/api/packs') and r.request.method=='POST') as response:
            p.locator(f'[data-action=download12][data-id={pack}]').click()
        assert response.value.ok
        assert response.value.request.post_data_json['source']=='china'
        wait(lambda:not api('packs')['busy'])
        packs=api('packs')
        assert next(x['ready'] for x in packs['items'] if x['id']==pack),packs
        print('PASS UI selected pack download and verified files',flush=True)
    previous=api('join',dict(title='北斗图纸',url=''))['id']
    api('room/'+previous+'/line',dict(text='陈可：北斗图纸交付标准是蓝色版本。'))
    line=api('state?id='+previous)['lines'][0]['id']
    api('harness/'+previous,dict(op='pin',line=line))
    api('meeting/'+previous+'/stop',{})
    mid=api('join',dict(title='北斗图纸跟进',url=''))['id']
    api('room/'+mid+'/line',dict(text='小周：请核对上次北斗图纸交付标准。'))
    wait(lambda:any(r['phase']=='已完成' for r in api('harness/'+mid,{})['runs']))
    assert api('harness/'+mid,{})['current']['steps'][0]['runtime']=='DSH'
    p.reload()
    selector=f'[data-action=meeting][data-id="{mid}"]'
    p.locator(selector+':visible').first.click()
    click('recordRoom')
    expect(p.locator('#capture select').first).to_be_hidden()
    click('close')
    click('agentFlow')
    p.locator('#agentGoal').fill('核对上次北斗图纸交付标准')
    click('agentStart')
    expect(p.locator('.agentFlow .agentRef').filter(has_text='蓝色版本').first).to_be_visible(timeout=15000)
    expect(p.locator('[data-action=agentSave]')).to_be_visible()
    p.screenshot(path='test-output/agent-flow20.png')
    expect(p.locator('.agentStep small').first).to_contain_text('DSH')
    click('agentSave')
    wait(lambda:any(x['title'].startswith('跟进 ·') for x in api('state')['notes']))
    assert not errors,errors
    print('PASS separate settings, folded device picker, live run, pinned memory, planning, approved note')
    b.close()
