from upgrade_local import root,run
from playwright.sync_api import sync_playwright,expect
import sys,tempfile
pkg=root.parent/'EchoDesk-Design20/v30/stats.notegen-plugin'
with tempfile.TemporaryDirectory() as tmp,run(sys.argv[1] if len(sys.argv)>1 else '',tmp) as api,sync_playwright() as pw:
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1440,'height':940})
    p.set_default_timeout(8000)
    p.on('pageerror',lambda e:print(str(e)[:140],flush=True))
    p.on('console',lambda e:print(e.text[:150],flush=True) if e.type=='error' else None)
    p.goto(api.base)
    p.get_by_text('跳过引导',exact=True).first.click()
    p.locator('#navigation [data-action=notes]').click()
    def click(x,where=p):where.get_by_role('button',name=x,exact=True).first.click()
    click('新建笔记')
    p.locator('#noteTitle').fill('周会讨论')
    p.locator('#note').fill(chr(96)*3+'markmap\n# 目标\n## 里程碑\n'+chr(96)*3)
    p.locator('[data-action=saveNote]').first.click()
    expect(p.locator('#saved')).to_contain_text('已保存')
    d=p.locator('.nbDialog')
    p.set_default_timeout(35000)
    p.locator('#navigation [data-id=插件]').click()
    click('发现',d)
    expect(d.locator('.plugins30 article').first).to_be_visible(timeout=35000)
    click('兼容',d)
    click('安装',d.locator('article').filter(has_text='top.notegen.markmap'))
    click('启用图表',d)
    click('关闭',d)
    click('阅读',p.locator('.nbModes'))
    try:
        expect(p.locator('.diagram24 img')).to_be_visible(timeout=22000)
        assert p.locator('.diagram24 img').evaluate("async img=>{await img.decode();return img.naturalWidth}")
    except Exception:
        print(p.locator('.nbRead').inner_text()[:200])
        raise
    click('重新渲染')
    click('源码',p.locator('.nbModes'))
    expect(p.locator('#note')).to_have_value(chr(96)*3+'markmap\n# 目标\n## 里程碑\n'+chr(96)*3)
    print('PASS')
    b.close()
