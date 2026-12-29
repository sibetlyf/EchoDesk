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
    p.locator('#note').fill('## 立项\n今天开始第二次验收。\n## 指标\n检查任务清单。')
    p.locator('[data-action=saveNote]').first.click()
    expect(p.locator('#saved')).to_contain_text('已保存')
    d=p.locator('.nbDialog')
    p.set_default_timeout(35000)
    p.locator('#navigation [data-id=插件]').click()
    click('发现',d)
    expect(d.locator('.plugins30 article').first).to_be_visible(timeout=35000)
    click('兼容',d)
    for name in ['top.notegen.themes','top.notegen.editor-statistics']:
        click('安装',d.locator('article').filter(has_text=name))
        if name.endswith('themes'):
            click('启用主题包',d)
            expect(d.get_by_text('恢复回声配色')).to_be_visible(timeout=35000)
            d.get_by_text('恢复回声配色').locator('..').locator('button').nth(1).click()
            assert p.evaluate('!!document.body.style.getPropertyValue("--bg")')
            click('恢复回声配色',d)
            click('发现',d)
        else:
            click('允许读取并启用',d)
            click('查看编辑器统计',d)
            expect(d.locator('pre')).to_contain_text('统计',timeout=10000)
    click('关闭',d)
    p.locator('#toolbar [data-action=capture19]').click()
    p.locator('#quickText23').fill('独立速记')
    click('存入收件箱')
    p.locator('#navigation [data-action=hub]').click()
    for mode in range(2):
        click('笔记',p.locator('.recent30'))
        expect(p.locator('.media30')).to_contain_text('周会讨论')
        p.locator('#toolbar [data-action=mode30]').click()
    print('Theme + command + capture + mixed records + two layouts PASS')
    b.close()
