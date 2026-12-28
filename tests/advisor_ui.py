"""End-to-end advice and conflict drill using synthetic speech text entered in the app."""
from playwright.sync_api import sync_playwright
from upgrade_local import run,root
from datetime import datetime,timedelta
import sys,tempfile,time
with tempfile.TemporaryDirectory() as folder,run(sys.argv[1] if len(sys.argv)>1 else '',folder) as api,sync_playwright() as pw:
    api('settings/save',dict(provider='rules',agent=True,recall=True))
    b=pw.chromium.launch(channel='msedge',headless=True)
    p=b.new_page(viewport={'width':1440,'height':940})
    p.set_default_timeout(7200)
    problems=[]
    p.on('pageerror',lambda e:problems.append(str(e)))
    p.goto(api.base)
    def click(k):p.locator('[data-action="'+k+'"]:visible').first.click()
    def speak(text):
        p.locator('#manual').fill(text)
        click('append')
        p.locator('#lines').get_by_text(text.split('：')[-1],exact=False).first.wait_for()
    def open_advice(label):
        z=p.locator('#answerTip')
        z.get_by_text(label,exact=True).click()
        return z.locator('.answer15')
    try:
        p.get_by_text('跳过引导',exact=True).click()
        click('calendar')
        p.locator('#schedule [name=title]').fill('星河 · 发布协调')
        p.locator('#schedule [name=due]').fill((datetime.now()+timedelta(minutes=45)).isoformat(timespec='seconds'))
        p.locator('#schedule [name=platform]').select_option('local')
        click('schedule')
        click('joinEvent')
        speak('陈可：我负责周五提交星河测试报告。')
        speak('陈可：星河测试报告进度已完成百分之七十。')
        t=time.perf_counter()
        speak('周宁：星河测试报告进度多少？')
        card=open_advice('查看建议')
        card.get_by_text('最近一次提到的进度为',exact=False).wait_for()
        assert '70%' in card.inner_text()
        print('typed question through UI to expanded answer',round(time.perf_counter()-t,2),'seconds',flush=True)
        p.wait_for_timeout(300)
        p.screenshot(path='test-output/advice15.png')
        card.get_by_text('任务轨迹',exact=True).click()
        assert '70%' in p.locator('.taskTrail14').inner_text()
        click('close')
        click('dismissAnswer')
        assert not p.locator('#answerTip').inner_text()
        speak('陈可：星河版本确定周四发布。')
        speak('周宁：小林，星河版本什么时候发布？')
        card=open_advice('查看建议')
        card.get_by_text('用作回复草稿',exact=True).click()
        p.locator('#dialog').get_by_text('按原话核对。',exact=False).wait_for()
        click('close')
        speak('吴芳：星河版本确定周五发布。')
        speak('林夕：星河版本什么时候发布？')
        card=open_advice('核对冲突')
        assert '周四' in card.inner_text() and '周五' in card.inner_text()
        p.wait_for_timeout(330)
        assert card.get_by_text('用作回复草稿',exact=True).count()==0
        p.screenshot(path='test-output/conflict15.png')
        card.get_by_text('对照另一条',exact=True).click()
        assert not problems,problems
        print('PASS typed transcript, task linkage, dismissal, draft handoff and conflicting dates',flush=True)
    except Exception:
        print('errors',problems,p.locator('body').inner_text()[-550:],flush=True)
        p.screenshot(path='test-output/advice15-error.png')
        raise
    finally:b.close()
