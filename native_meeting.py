"""Windows meeting detection and per-invitation UI Automation."""

import ctypes as ct
from ctypes import wintypes as w
from pathlib import Path
import functools
import re
import subprocess
import threading
import time
import webbrowser
import winreg
from urllib.parse import urlsplit, parse_qs
import psutil

APPS = {
    "wemeet": ("腾讯会议", "wemeet.exe", "wemeetapp.exe", "tencentmeeting.exe", "wemeetlauncher.exe"),
    "cloudvideo": (
        "移动会议",
        "cloudvideo.exe",
        "ydmeeting.exe", "cloudmeeting.exe", "mobilemeeting.exe",
        "chinamobilemeeting.exe",
    ),
    "feishu": (
        "飞书会议",
        "feishu.exe",
        "lark.exe",
        "feishu-meeting.exe", "feishumeeting.exe", "lark-meeting.exe",
        "larkmeeting.exe",
    ),
    "dingtalk": ("钉钉会议", "dingtalk.exe", "dingtalk64.exe", "dingtalkmeeting.exe", "dingtalkmain.exe"),
}
HOSTS = {
    "meeting.tencent.com": "wemeet",
    "meeting.qq.com": "wemeet",
    "vc.feishu.cn": "feishu",
    "meeting.dingtalk.com": "dingtalk",
}
PROCS = {p: k for k, apps in APPS.items() for p in apps[1:]}
ROOT = Path(__file__).parent
_lock = threading.Lock()


def running():
    return {
        p.pid: p.info["name"].lower()
        for p in psutil.process_iter(["name"])
        if (p.info["name"] or "").lower() in PROCS
    }


def discover(expected=""):
    processes = running()
    user = ct.windll.user32
    user.GetForegroundWindow.restype = w.HWND
    fg = user.GetForegroundWindow()
    windows = []

    @ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        pid = w.DWORD()
        user.GetWindowThreadProcessId(w.HWND(hwnd), ct.byref(pid))
        if pid.value not in processes or not user.IsWindowVisible(w.HWND(hwnd)):
            return True
        cls = ct.create_unicode_buffer(160)
        rect = w.RECT()
        user.GetClassNameW(w.HWND(hwnd), cls, len(cls))
        user.GetWindowRect(w.HWND(hwnd), ct.byref(rect))
        title = ct.create_unicode_buffer(512)
        user.GetWindowTextW(w.HWND(hwnd), title, len(title))
        match = bool(
            expected
            and title.value == expected
            and title.value not in ("腾讯会议", "会议详情", "移动会议", "飞书", "钉钉")
        )
        windows.append(
            dict(
                matched=match,
                proc=processes[pid.value],
                cls=cls.value,
                w=rect.right - rect.left,
                h=rect.bottom - rect.top,
                front=hwnd == fg,
            )
        )
        return True

    user.EnumWindows(visit, 0)
    return dict(processes=sorted(set(processes.values())), windows=windows)


def parse(url):
    match = re.fullmatch(
        r"echo-room:(wemeet|cloudvideo|feishu|dingtalk):([0-9]{6,11})", url
    )
    if match:
        return match.groups()
    u = urlsplit(url)
    key = HOSTS.get(u.hostname)
    if not key:
        return None, None
    found = re.search(r"/(?:j|share|join)/([0-9]{6,11})(?:/|$)", u.path)
    if found:
        return key, found[1]
    for k, v in parse_qs(u.query).items():
        if k.lower() in (
            "meeting_code",
            "meetingcode",
            "meetingid",
            "meeting_id",
            "code",
        ) and re.fullmatch("[0-9]{6,11}", v[0]):
            return key, v[0]
    return key, None


def invitation(data):
    value = data.get("url", "").strip()
    platform = data.get("platform", "")
    if not value:
        return ""
    if re.fullmatch(r"[0-9 \-]+", value):
        digits = re.sub(r"[ \-]", "", value)
        if platform not in APPS:
            raise ValueError("请输入平台和会议号，或粘贴官方邀请链接")
        if (
            not re.fullmatch("[0-9]{6,11}", digits)
            or not digits.strip("0")
            or platform == "wemeet"
            and len(digits) < 9
        ):
            raise ValueError("请核对会议号的位数")
        return f"echo-room:{platform}:{digits}"
    return value


@functools.lru_cache(maxsize=1)
def installed(bucket=None):
    result = {}
    for hive in [winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE]:
        for view in [winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY]:
            try:
                with winreg.OpenKey(
                    hive,
                    r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                    0,
                    winreg.KEY_READ | view,
                ) as reg:
                    for i in range(winreg.QueryInfoKey(reg)[0]):
                        try:
                            with winreg.OpenKey(reg, winreg.EnumKey(reg, i)) as sub:
                                exe = Path(
                                    winreg.QueryValueEx(sub, "DisplayIcon")[0]
                                    .split(",")[0]
                                    .strip('"')
                                )
                                if (
                                    exe.name.lower() in PROCS
                                    and exe.is_absolute()
                                    and exe.is_file()
                                ):
                                    result[PROCS[exe.name.lower()]] = exe
                        except OSError:
                            pass
            except OSError:
                pass
    return result


def launch(url):
    key, code = parse(url)
    if not url.startswith("echo-room:"):
        return webbrowser.open(url)
    if not key or not code:
        return False
    path = installed().get(key)
    if not path:
        return any(PROCS[x] == key for x in running().values())
    subprocess.Popen(
        [str(path)], cwd=path.parent, creationflags=subprocess.CREATE_NO_WINDOW
    )
    return True



call_state=""
def start(db,event,url):
    from callwatch import desktop,ui_probe,classify
    key,code=parse(url)
    def report(text):
        with db() as c:
            c.execute("update calendar set state=? where id=? and url=? and state!='已取消' and mid in (select id from meetings where status in ('准备中','录制中','已暂停'))",(text,event,url))
    def windows():
        return desktop().get(key,{}).get("windows",[])
    def active():
        with db() as c:
            return bool(c.execute("""select 1 from calendar e join meetings m on e.mid=m.id
                where e.id=? and e.url=? and e.state!='已取消'
                and m.status in ('准备中','录制中','已暂停')""",(event,url)).fetchone())
    def run():
        try:
            if not active():return
            old=windows()
            if classify(key,old,ui_probe([w[0] for w in old])) in ('live','reconnect','waiting'):
                report("当前已有通话或在等候，请手动确认")
                return
            if not active():return
            if not launch(url):
                report("未找到客户端，请先启动软件或使用邀请链接")
                return
            if not code:
                report("链接已打开，缺少可核验的会议号，请手动加入")
                return
            submitted=False
            report("等待客户端显示会议号和音视频设置")
            deadline=time.monotonic()+35
            while time.monotonic()<deadline:
                wins=windows()
                if not active():return
                handles=[w[0] for w in wins]
                state=ui_probe(handles, None if submitted else code,key)
                if not active():return
                if state=='live':
                    report("已发现会中控件，请核对会场")
                    return
                first_submit=not submitted and state=='submitted'
                if state=='uncertain':
                    report('未收到客户端确认，请手动核对是否已加入')
                    return
                if state in ('waiting','submitted') and not submitted:
                    submitted=True
                    report('已提交，等待主持人准入')
                if state in ('privacy','mismatch','ended','reconnect'):
                    report({'privacy':'无法确认麦克风和摄像头已关闭，请手动点击加入','mismatch':'会议号不一致，已停止自动操作','ended':'会议已结束','reconnect':'客户端正在重连'}[state])
                    return
                # Advance on real transitions. After submit all probes are read-only.
                if first_submit or state in ('filled','opened'):
                    time.sleep(.09)
                elif submitted:time.sleep(.35 if time.monotonic()<deadline-30 else .8)
                else:time.sleep(.18 if time.monotonic()<deadline-32 else .48)
            report("等待超时，请在客户端确认入会")
        except Exception:
            report("客户端暂不可用，请手动加入")
        finally:_lock.release()
    if not _lock.acquire(False):report('已有入会操作，请手动确认')
    else:threading.Thread(target=run,daemon=True).start()

def platforms():
    from callwatch import APPS,desktop,classify
    running_apps=desktop()
    installed_apps=installed(int(time.monotonic()//60))
    for k,(name,*_) in APPS.items():
        windows=running_apps.get(k,{}).get('windows',[])
        active=classify(k,windows)=='live'
        yield dict(id=k,name=name,running=k in running_apps,active=active,
            status='会议中' if active else '运行中' if k in running_apps else '已安装' if k in installed_apps else '未检测到')

