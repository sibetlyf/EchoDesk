"""Per-invitation opt-in. Never infer attendance from a successful launch."""

import re
import native_meeting as native
import threading
from urllib.parse import urlsplit
from time import monotonic


def supported(url):
    if native.parse(url)[0]:
        return True
    u = urlsplit(url)
    return u.hostname == "meet.google.com" and bool(
        re.fullmatch(r"/[a-z]{3}-[a-z]{4}-[a-z]{3}/?", u.path)
    )


def attempt(page, url, report, seconds=120, active=lambda:True):
    target = urlsplit(url).path.rstrip("/")
    deadline = monotonic() + seconds
    clicked = False
    last = ""
    while monotonic() < deadline and not page.is_closed():
        if not active():return
        u = urlsplit(page.url)
        status = "请登录或手动加入"
        if (
            u.scheme == "https"
            and u.netloc == "meet.google.com"
            and u.path.rstrip("/") == target
        ):
            outcome = page.evaluate(
                r"""sent => {
              const visible = el => el.getClientRects().length && !el.disabled &&
                el.getAttribute('aria-disabled')!=='true' && getComputedStyle(el).visibility==='visible'
              const buttons = [...document.querySelectorAll('button,[role=button]')].filter(visible)
              const label = b => (b.getAttribute('aria-label') || b.innerText || '').trim()
              const find = re => buttons.filter(b=>re.test(label(b)))
              if(find(/^(Leave call|退出通话|挂断|离开通话)(\s|$)/i).length)return 'in'
              if(/waiting for (someone|the host)|asked to join|等待.*(加入|批准|允许)/i.test(document.body.innerText))return 'waiting'
              if(!find(/^(Turn on microphone|开启麦克风|打开麦克风|取消静音)(\s|$|（)/i).length ||
                 !find(/^(Turn on camera|开启摄像头|打开摄像头)(\s|$|（)/i).length ||
                 find(/^(Turn off (microphone|camera)|关闭麦克风|关闭摄像头)/i).length)return 'unsafe'
              const join=find(/^(Join now|Ask to join|立即加入|申请加入|请求加入)$/i)
              if(join.length!==1)return 'manual'
              if(!sent) join[0].click(); return 'sent'
            }""",
                clicked,
            )
            clicked |= outcome == "sent"
            status = {
                "in": "已入会",
                "waiting": "等待放行",
                "unsafe": "请确认麦克风与摄像头已关闭",
                "manual": "请在浏览器确认",
                "sent": "已提交加入请求",
            }[outcome]
            if clicked and outcome not in ("in", "waiting"):
                status = "已提交加入请求"
        if status != last:
            report(status)
            last = status
        if status == "已入会":
            return
        page.wait_for_timeout(380)
    report("窗口已关闭" if page.is_closed() else "请手动核对入会状态")


_guard = threading.Lock()


def start(db, event, url, folder):
    if native.parse(url)[0]:
        return native.start(db, event, url)

    def active():
        with db() as c:
            return bool(c.execute("""select 1 from calendar e join meetings m on e.mid=m.id
                where e.id=? and e.url=? and e.state!='已取消'
                and m.status in ('准备中','录制中','已暂停')""",(event,url)).fetchone())

    def report(status):
        with db() as c:
            c.execute(
                "update calendar set state=? where id=? and url=? and state!='已取消' and mid in (select id from meetings where status in ('准备中','录制中','已暂停'))", (status, event, url)
            )

    def work():
        try:
            if not active():return
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                context = pw.chromium.launch_persistent_context(
                    str(folder / "meet-profile"),
                    channel="msedge",
                    headless=False,
                    args=["--disable-audio-input", "--disable-video-capture"],
                )
                page = context.pages[0] if context.pages else context.new_page()
                try:
                    if not active():return
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    attempt(page, url, report,active=active)
                except Exception:
                    report("请手动核对入会状态")
                while context.pages:
                    context.pages[0].wait_for_timeout(1500)
        except Exception:
            if "context" not in locals():
                report("启动失败，请检查 Edge 和 Playwright")
        finally:
            _guard.release()

    if not supported(url):
        report("请手动加入")
    elif _guard.acquire(False):
        threading.Thread(target=work, daemon=True).start()
    else:
        report("专用窗口占用，请手动加入")
