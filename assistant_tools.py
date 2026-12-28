from datetime import datetime
import re
from urllib.parse import urlsplit
import uuid
import psutil
import native_meeting as native

PLATFORMS = {
    **{p: native.APPS[k][0] for p, k in native.PROCS.items()},
    "zoom.exe": "Zoom",
    "ms-teams.exe": "Teams",
    "teams.exe": "Teams",
    "wemeetapp.exe": "腾讯会议",
    "wemeet.exe": "腾讯会议",
    "voovmeeting.exe": "VooV",
    "webex.exe": "Webex",
    "feishu.exe": "飞书",
    "dingtalk.exe": "钉钉",
}
MEETING_HOSTS = (
    "meeting.tencent.com",
    "meeting.qq.com",
    "teams.microsoft.com",
    "teams.live.com",
    "teams.cloud.microsoft",
    "zoom.us",
    "zoom.com",
    "meet.google.com",
    "webex.com",
    "vc.feishu.cn",
    "meeting.dingtalk.com",
)


def clients():
    result = set()
    for proc in psutil.process_iter(["name"]):
        label = PLATFORMS.get((proc.info["name"] or "").lower())
        if label:
            result.add(label)
    return sorted(result)


def validate_schedule(data):
    due = datetime.fromisoformat(data["due"])
    if due <= datetime.now():
        raise ValueError("请选择将来的本地时间")
    return (
        data["title"].strip() or "计划会议",
        due.isoformat(timespec="seconds"),
        ("echo-local:" + uuid.uuid4().hex)
        if data.get("platform") == "local"
        else meeting_url(native.invitation(data)),
    )


def meeting_url(value):
    url = value.strip()
    if url.startswith("echo-room:") and native.parse(url)[0]:
        return url
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (
        parts.scheme != "https"
        or parts.username
        or parts.password
        or parts.port not in (None, 443)
        or "\\" in url
        or re.search(r"\s", url)
        or not any(host == root or host.endswith("." + root) for root in MEETING_HOSTS)
    ):
        raise ValueError("请使用会议平台的官方 HTTPS 邀请链接")
    return url


def recent_room(c,url):
    if not url:return None
    row=c.execute("""select m.id from meetings m join rooms r on r.mid=m.id
        where r.url=? and m.status in ('准备中','录制中','已暂停')
        and (m.status!='准备中' or m.created>=datetime('now','localtime','-15 minutes'))
        order by m.rowid desc limit 1""",(url,)).fetchone()
    return row[0] if row else None

def prepare(c, title, url, force=False):
    import uuid

    if not force and (existing:=recent_room(c,url)):
        return existing
    mid = uuid.uuid4().hex
    c.execute(
        "insert into meetings(id,title,status) values(?,?,'准备中')", (mid, title)
    )
    if url:
        c.execute("insert into rooms values(?,?)", (mid, url))
    return mid


def tick(db, open_link, now, auto=None):
    stamp = now.isoformat(timespec="seconds")
    with db() as c:
        c.execute("begin immediate")
        c.execute(
            """update calendar set state='已错过' where state='已计划'
                     and datetime(due,'+5 minutes')<datetime(?)""",
            (stamp,),
        )
        row = c.execute(
            "select * from calendar where state='已计划' and due<=? order by due limit 1",
            (stamp,),
        ).fetchone()
        if not row:
            return
        local = bool(re.fullmatch("echo-local:[a-f0-9]{32}", row["url"]))
        url = row["url"] if local else meeting_url(row["url"])
        if not local and (mid:=recent_room(c,url)):
            c.execute("update calendar set state='已关联会议',mid=? where id=?",(mid,row['id']))
            return
        mid = prepare(c, row["title"], "" if local else url, True)
        c.execute(
            "update calendar set state='正在打开',mid=? where id=?", (mid, row["id"])
        )
    if local:
        with db() as c:
            c.execute("update calendar set state='已建档' where id=?", (row["id"],))
        if auto and row["auto"]:
            auto(row["id"], url)
        return
    if row["auto"] and auto:
        auto(row["id"], url)
        return
    try:
        success = native.launch(url) if url.startswith("echo-room:") else open_link(url)
    except OSError:
        success = False
    with db() as c:
        c.execute(
            "update calendar set state=? where id=?",
            ("已请求打开" if success else "打开失败", row["id"]),
        )
