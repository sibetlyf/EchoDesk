"""Local Edge playback from the real app, no physical devices or cloud services."""
from upgrade_local import root,run
import sys,tempfile,requests
from playwright.sync_api import sync_playwright,expect

with tempfile.TemporaryDirectory() as data,run(sys.argv[1] if len(sys.argv)>1 else '',data) as api,sync_playwright() as pw:
    b=pw.chromium.launch(channel='msedge',headless=True,args=['--mute-audio'])
    p=b.new_page(viewport={'width':1200,'height':760})
    p.set_default_timeout(10000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(api.base)
    button=p.locator('.promoOpen')
    movie=p.locator('.promoMovie')
    video=movie.locator('video')
    expect(button).to_be_in_viewport()
    assert not video.get_attribute('src')
    assert requests.get(api.base+'/promo/EchoDesk-Promo.mp4',headers={'Range':'bytes=0-99'}).status_code==206
    assert requests.get(api.base+'/promo/film.js').status_code==404
    def check(predicate):
        for _ in range(80):
            if video.evaluate(predicate):return
            p.wait_for_timeout(100)
        raise AssertionError(video.evaluate('v=>[v.currentTime,v.readyState,v.error?.message,v.paused]'))
    for stage in ['tour','home']:
        expect(button).to_be_in_viewport()
        p.screenshot(path=root/'test-output'/('promo-'+stage+'.png'))
        button.click()
        expect(movie).to_be_visible()
        check('v=>v.currentTime>.28')
        assert video.evaluate('v=>v.videoWidth===1920 && Math.abs(v.duration-40)<.2')
        video.evaluate('v=>v.currentTime=20')
        check('v=>v.currentTime>20.1')
        assert movie.evaluate('d=>d.clientHeight>=d.scrollHeight-1')
        if stage=='tour':
            p.keyboard.press('Escape')
        else:movie.locator('button').click()
        expect(movie).not_to_be_visible()
        check("v=>!v.hasAttribute('src')")
        if stage=='tour':
            p.get_by_text('跳过引导',exact=True).first.click()
            p.locator('.replay14').wait_for()
            p.set_viewport_size({'width':920,'height':650})
        print('PASS',stage,'play, seek, stop and unload',flush=True)
    button.click()
    check('v=>v.currentTime>.2')
    def recording(route):
        result=route.fetch()
        data=result.json()
        data.update(recording={'level':0},meetings=[])
        route.fulfill(response=result,json=data)
    p.route('**/api/state?*',recording)
    expect(movie).not_to_be_visible(timeout=12000)
    expect(button).to_be_disabled()
    check("v=>v.paused&&!v.hasAttribute('src')")
    print('PASS simulated recording state stops playback')
    assert not errors,errors
    b.close()
