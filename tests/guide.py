"""Check the installed home link and the standalone manual offline."""
from pathlib import Path
import tempfile,sys
from playwright.sync_api import sync_playwright
from upgrade_local import run
root=Path(__file__).resolve().parents[1]
def verify(p,suffix):
    errors=[]
    p.on('pageerror',lambda err:errors.append(str(err)))
    p.locator('#ch1').wait_for()
    assert p.locator('section').count()==11
    assert p.locator('nav a').count()==11
    assert p.locator('img').count()==7
    for pic in p.locator('img').all():
        pic.scroll_into_view_if_needed()
        pic.evaluate('el=>el.decode()')
        assert pic.evaluate('el=>el.naturalWidth')>900
    p.evaluate("scrollTo(0,0)")
    p.wait_for_timeout(170)
    p.screenshot(path=str(root/'test-output'/('manual-'+suffix+'.png')))
    for width in [1440,1024,390]:
        p.set_viewport_size({'width':width,'height':860})
        assert p.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
    p.set_viewport_size({'width':1280,'height':860})
    p.locator('#find').fill('评分滑块')
    assert p.locator('section:visible').count()==1
    p.locator('nav a[href="#ch6"]').click()
    p.locator('#find').fill('zzzmissing')
    p.locator('#empty').wait_for(timeout=1600)
    p.keyboard.press('Escape')
    assert p.locator('section:visible').count()==11
    p.locator('#mode').click()
    assert p.locator('body.day').count()==1
    p.locator('nav a[href="#ch5"]').click()
    assert p.url.endswith('#ch5')
    assert p.locator('pre').count()==3
    assert p.locator('pre').filter(has_text='产品周会').count()==1
    assert not errors,errors
    print('PASS',suffix,'11 chapters, 7 images, search, 390/1024/1440, Esc, theme, anchors')
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1440,'height':900})
    p.goto((root/'release/UserGuide.html').as_uri())
    verify(p,'offline')
    p.close()
    if len(sys.argv)>1:
        with tempfile.TemporaryDirectory() as data,run(sys.argv[1],data) as api:
            base=api.base
            p=b.new_page(viewport={'width':1440,'height':900})
            p.goto(base)
            with p.expect_popup() as popup:
                p.get_by_role('link',name='操作手册').click()
            verify(popup.value,'installed')
            popup.value.close()
            p.get_by_text('跳过引导',exact=True).click()
            p.locator('.replay14 a[href="/guide.html"]').wait_for()
    b.close()
