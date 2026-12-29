"""Opt-in Windows push-to-talk. No system-wide keyboard hook."""

import ctypes as ct
from ctypes import wintypes as w
import time
import tkinter as tk
import win32clipboard as clipboard
import pythoncom
import cloud_audio, meeting_stream
from speech import mono, np
import pyaudiowpatch as pa
import engine

user = ct.windll.user32
user.GetForegroundWindow.restype = w.HWND
user.GetWindowThreadProcessId.argtypes = [w.HWND, ct.POINTER(w.DWORD)]
user.SetForegroundWindow.argtypes = [w.HWND]
user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ct.c_int]
user.GetWindowLongW.argtypes = [w.HWND, ct.c_int]
MODES = {32: "听写", 81: "提问", 69: "改写"}
status = "未启用"


class WindowInfo(ct.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("flags", w.DWORD),
        ("active", w.HWND),
        ("focus", w.HWND),
        ("capture", w.HWND),
        ("menu", w.HWND),
        ("move", w.HWND),
        ("caret", w.HWND),
        ("position", w.RECT),
    ]


def target():
    hwnd = user.GetForegroundWindow()
    pid = w.DWORD()
    info = WindowInfo()
    info.size = ct.sizeof(info)
    thread = user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    if not hwnd or not user.GetGUIThreadInfo(thread, ct.byref(info)) or not info.focus:
        return None
    name = ct.create_unicode_buffer(128)
    user.GetClassNameW(info.focus, name, 128)
    if "edit" in name.value.lower() and user.GetWindowLongW(info.focus, -16) & 32:
        return None
    return hwnd, info.focus, pid.value


def shortcut(letter):
    for key, flag in ((17, 0), (ord(letter), 0), (ord(letter), 2), (17, 2)):
        user.keybd_event(key, 0, flag, 0)


def read_text():
    clipboard.OpenClipboard()
    try:
        return (
            clipboard.GetClipboardData(13)
            if clipboard.IsClipboardFormatAvailable(13)
            else ""
        )
    finally:
        clipboard.CloseClipboard()


def replace_clipboard(value):
    clipboard.OpenClipboard()
    try:
        clipboard.EmptyClipboard()
        if value:
            clipboard.SetClipboardText(value, 13)
    finally:
        clipboard.CloseClipboard()


# Port of OpenLess windows/host/src/unicode_keystroke.rs with no Enter/Tab events.
class Keyboard(ct.Structure):
    _fields_ = [
        ("vk", w.WORD),
        ("scan", w.WORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", ct.c_size_t),
    ]


class Input(ct.Structure):
    _fields_ = [("kind", w.DWORD), ("keyboard", Keyboard), ("padding", ct.c_byte * 8)]


def type_unicode(window, text):
    if not text or any(ord(ch) < 32 for ch in text):
        raise ValueError("多行或控制字符请使用粘贴")
    sent = 0
    for pos in range(0, len(text), 16):
        if (
            not window
            or target() != window
            or any(user.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92))
        ):
            raise ValueError(f"焦点或修饰键变化，已输入 {sent} 字，请核对")
        chunk = text[pos : pos + 16]
        units = memoryview(chunk.encode("utf-16-le")).cast("H")
        events = (Input * (len(units) * 2))()
        for i, unit in enumerate(units):
            for offset, flag in enumerate((4, 6)):
                event = events[2 * i + offset]
                event.kind = 1
                event.keyboard.scan = unit
                event.keyboard.flags = flag
        if user.SendInput(len(events), events, ct.sizeof(Input)) != len(events):
            raise ValueError(f"输入可能不完整，请从第 {sent+1} 字起核对")
        sent += len(chunk)
        time.sleep(0.012)


def transfer(window, value=None):
    if not window or window != target():
        raise ValueError("输入位置已改变，请复制草稿")
    for key in (17, 18, 16):
        if user.GetAsyncKeyState(key) & 0x8000:
            raise ValueError("请松开修饰键后重试")
    original = pythoncom.OleGetClipboard() if user.CountClipboardFormats() else None
    before = user.GetClipboardSequenceNumber()
    own = None
    try:
        if value is not None:
            replace_clipboard(value)
            own = user.GetClipboardSequenceNumber()
            if target() != window:
                raise ValueError("目标变化，已暂停写入")
            shortcut("V")
            time.sleep(0.32)
        else:
            shortcut("C")
            for _ in range(30):
                time.sleep(0.015)
                if before != user.GetClipboardSequenceNumber():
                    break
            own = user.GetClipboardSequenceNumber()
            if own == before:
                return ""
            return read_text()
    finally:
        if (
            own is not None
            and own != before
            and user.GetClipboardSequenceNumber() == own
        ):
            pythoncom.OleSetClipboard(original)
            if original:
                pythoncom.OleFlushClipboard()


def preview(root, window, mode, text, selected="", save=None,follow=None,predict=None):
    root.title("回声 · " + mode)
    root.geometry("600x320+100+100")
    root.configure(bg="#15141b")
    root.attributes("-topmost", True)
    label = tk.Label(
        root,
        text=mode + " · 核对后可写入原窗口",
        bg="#15141b",
        fg="#d4bafa",
        font=("Microsoft YaHei", 11),
    )
    label.pack(pady=10)
    field = tk.Text(
        root,
        background="#24202b",
        fg="white",
        insertbackground="white",
        font=("Microsoft YaHei", 11),
        wrap="word",
        relief="flat",
        padx=12,
        pady=10,
        height=7,
    )
    field.pack(fill="both", expand=True, padx=15)
    field.insert("1.0", text)
    import queue,threading
    answer_box=queue.SimpleQueue()
    if follow:
        root.geometry('620x422+100+100')
        draft=tk.StringVar()
        query=tk.Entry(root,textvariable=draft,bg='#302a42',fg='white',insertbackground='white',font=('Microsoft YaHei',11))
        query.pack(fill='x',padx=15,pady=6)
        suggestion=tk.StringVar()
        def offer(*args):
            choices=predict(draft.get()) if predict else []
            suggestion.set(choices[0] if choices else '')
        def take(*args):
            if not suggestion.get():return
            draft.set(suggestion.get());query.icursor('end');query.focus_set()
            return 'break'
        def send(*args):
            question=draft.get().strip()
            if not question or query['state']=='disabled':return
            label.configure(text='正在核对…')
            query.configure(state='disabled')
            def worker():
                try:answer_box.put(follow(question))
                except Exception as error:answer_box.put(str(error))
            threading.Thread(target=worker,daemon=True).start()
        tk.Button(root,textvariable=suggestion,command=take,background='#2c2440',fg='#e1d3ff',relief='flat').pack(pady=2)
        tk.Label(root,text='追问　Tab 采纳建议　Enter 询问　Esc 关闭',background='#15141b',fg='#d3c9e5').pack()
        draft.trace_add('write',offer);offer()
        query.bind('<Tab>',take);query.bind('<Return>',send)


    row = tk.Frame(root, bg="#15141b")
    row.pack(pady=12)
    done = False

    def close(*args):
        nonlocal done
        done = True

    def deliver(direct=False):
        try:
            value = field.get("1.0", "end-1c")
            if not value.strip() or not window:
                raise ValueError("请复制草稿")
            if not user.SetForegroundWindow(window[0]):
                raise ValueError("请手动恢复原窗口或复制草稿")
            time.sleep(0.16)
            if mode == "改写" and (not selected or transfer(window) != selected):
                raise ValueError("原选区已变化，请复制草稿")
            import dsh_bridge
            def write():
                if mode=='改写' and transfer(window)!=selected:
                    raise ValueError('原选区已改变，已停止写入')
                (type_unicode if direct else transfer)(window,value)
            dsh_bridge.authorized('write_selection',write)
            close()
        except Exception as exc:
            label.configure(text=str(exc)[:50])
            root.lift()

    actions = [
        ("取消", close),
        ("复制", lambda: replace_clipboard(field.get("1.0", "end-1c"))),
    ]
    if save:

        def archive():
            try:
                save(field.get("1.0", "end-1c"))
                close()
            except Exception as exc:
                label.configure(text=str(exc)[:50])

        actions.append(("存为笔记", archive))
    if window:
        actions.append(("粘贴", deliver))
        actions.append(("直接输入", lambda: deliver(True)))
    for title, fn in actions:
        tk.Button(
            row,
            text=title,
            command=fn,
            bg="#60269c",
            fg="white",
            borderwidth=0,
            padx=18,
            pady=7,
        ).pack(side="left", padx=6)
    root.protocol("WM_DELETE_WINDOW", close)
    root.bind("<Escape>", close)
    root.deiconify()
    field.focus_set()
    while not done:
        if follow and not answer_box.empty():
            field.delete('1.0','end');field.insert('1.0',answer_box.get())
            query.configure(state='normal');draft.set('')
            label.configure(text='追问结果 · 请核对来源')
        root.update()
        time.sleep(0.02)
    root.withdraw()
    for child in root.winfo_children():
        child.destroy()


def capture(key, cfg, blocked, level=None):
    with pa.PyAudio() as audio:
        device = (
            audio.get_device_info_by_index(int(cfg["mic"]))
            if cfg["mic"] not in ("default","",None)
            else audio.get_default_input_device_info()
        )
        if device.get("isLoopbackDevice"):
            raise ValueError("请在设置中选择麦克风")
        rate = int(device["defaultSampleRate"])
        channels = min(2, int(device["maxInputChannels"]))
        stream = audio.open(
            format=pa.paFloat32,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=device["index"],
        )
        frames = []
        parts, failed = [], []
        link=None
        sent=0
        def push(raw):
            nonlocal sent
            x=mono(np.frombuffer(raw,'float32').reshape(-1,channels),rate)
            link.feed(sent,x)
            sent+=len(x)
        if cfg.get("cloudDictation") and cloud_audio.streaming(cfg):
            link=meeting_stream.Track(cfg,lambda i,x,t:parts.append(t) if t else failed.append(True),
                lambda text:None,lambda status:None,lambda:failed.append(True))
        try:
            while user.GetAsyncKeyState(key) & 0x8000 and len(frames) < 1800:
                if user.GetAsyncKeyState(27) & 0x8000 or blocked():
                    return ""
                frames.append(stream.read(rate // 20))
                if link and not len(frames)%2:push(b''.join(frames[-2:]))
                if level:level(np.frombuffer(frames[-1],dtype=np.float32))
            if link and len(frames)%2:push(frames[-1])
        finally:
            stream.close()
            if link:link.close()
        if link and parts and not failed:return cloud_audio.correct(''.join(parts),cfg)
    if not frames:
        return ""
    samples = mono(
        np.frombuffer(b"".join(frames), "float32").reshape(-1, channels), rate
    )
    return cloud_audio.dictate(samples,dict(cfg,cloudDictation=False) if link else cfg)


def question(agent, cfg, mid, voice):
    with agent.db() as c:
        hits = c.execute(
            "select * from lines where m=? order by start desc,id desc limit 10", (mid,)
        ).fetchall()
        history = c.execute(
            "select question,answer from messages where mid=? order by id desc limit 2",
            (mid,),
        ).fetchall()
    answer = engine.ask(cfg, voice, hits, [tuple(r) for r in history])
    with agent.db() as c:
        c.execute(
            "insert into messages(mid,question,answer,refs) values(?,?,?,?)",
            (mid, voice, answer, ",".join(str(r["id"]) for r in hits)),
        )
    return answer


def process(root, key, agent, blocked):
    window = target()
    with agent.db() as c:
        cfg = agent.config(c)
        if cfg.get('cloudDictation'):cloud_audio.private(c,cfg)
        rooms = c.execute(
            "select id,title from meetings where status in ('准备中','已暂停','录制中')"
        ).fetchall()
        mid = rooms[0][0] if len(rooms) == 1 else None
    if blocked():
        raise ValueError("会议正在录制，请先暂停录音并确认会议端静音")
    root.title("回声 · " + MODES[key])
    root.geometry(f"408x68+{max(0,(root.winfo_screenwidth()-408)//2)}+{max(0,root.winfo_screenheight()-168)}")
    root.configure(bg="#261c33")
    banner = tk.Label(
        root,
        text="● "
        + (rooms[0][1][:10] + " · " if mid else "")
        + MODES[key]
        + (" · 云端" if cfg.get("cloudDictation") else "中") + " · 松开结束 · Esc 取消",
        bg="#261c33",
        fg="white",
    )
    banner.pack(expand=True)
    meter=tk.Canvas(root,width=204,height=23,bg='#261c33',highlightthickness=0)
    meter.pack(pady=(0,5))
    bars=[2]*25
    def level(samples):
        bars.pop(0)
        bars.append(min(11,2+int(np.sqrt(np.mean(samples*samples))*95)))
        meter.delete('all')
        for i,h in enumerate(bars):
            meter.create_line(i*8+5,12-h,i*8+5,12+h,width=4,fill='#c195ff',capstyle=tk.ROUND)
        root.update()
    root.attributes("-topmost", True)
    root.deiconify()
    root.update()
    try:
        voice = capture(key, cfg, blocked,level)
    finally:
        root.withdraw()
        banner.destroy()
        meter.destroy()
    if not voice:
        return
    selected = ""
    try:
        if key == 69:
            if not window or not user.SetForegroundWindow(window[0]):
                raise ValueError("无法恢复选区")
            time.sleep(0.2)
            selected = transfer(window)
            if not selected:
                raise ValueError("请先选中文本")
            prompt = "指令：" + voice + "\n选区：" + selected[:4000]
        else:
            prompt = voice
        instruction = {
            32: "整理听写，去除口头语，保留所有原意、人名、数字和否定。只返回整理稿。",
            81: "用中文回答问题。",
            69: "根据指令改写选区，保留事实，只输出改写稿。",
        }[key]
        from reminders import parse
        entries=parse(voice) if key==32 else []
        if entries:
            text="\n".join(f"{i}. {when} {title}".strip() for i,(title,when) in enumerate(entries,1))
        elif key == 81 and mid:
            text = question(agent, cfg, mid, voice)
        else:
            text = engine.chat(cfg, instruction, prompt) or voice
        if key == 69 and cfg["provider"] == "rules":
            window = None
    except Exception as exc:
        text = voice + "\n\n" + str(exc)
        window = None

    def archive(value):
        if not value.strip():
            raise ValueError("请先输入内容")
        with agent.db() as c:
            c.execute(
                "insert into notes(title,body,meeting) values(?,?,?)",
                ("语音" + MODES[key] + " · " + voice[:18], value, mid),
            )

    def follow(q):
        if mid:return question(agent,cfg,mid,q)
        return engine.chat(cfg,"基于前文回答追问，不能确认时说明。",voice+'\n'+text[:1200]+'\n'+q) or '请先选择语言模型或关联会议'
    def predict(q):
        if not cfg.get('predict'):return []
        import briefcase
        with agent.db() as c:return briefcase.predictions(c,'voice',mid,q)
    preview(root, window, MODES[key], text, selected, archive,follow if key==81 else None,predict)


def listen(agent, blocked):
    global status
    pythoncom.OleInitialize()
    root = None
    registered = []
    msg = w.MSG()
    last = 0
    while True:
        if time.monotonic() - last > 1:
            last = time.monotonic()
            with agent.db() as c:
                enabled = engine.settings(c)["hotkeys"]
            if enabled and not registered:
                for key in MODES:
                    if user.RegisterHotKey(None, key, 0x4003, key):
                        registered.append(key)
                status = (
                    "已启用：" + "、".join(MODES[k] for k in registered)
                    if registered
                    else "快捷键冲突"
                )
            if not enabled and registered:
                for key in registered:
                    user.UnregisterHotKey(None, key)
                registered.clear()
                status = "未启用"
        if (
            user.PeekMessageW(ct.byref(msg), None, 0x312, 0x312, 1)
            and msg.wParam in registered
        ):
            try:
                if root is None:
                    root = tk.Tk()
                    root.withdraw()
                process(root, msg.wParam, agent, blocked)
            except Exception as exc:
                status = "语音输入失败：" + str(exc)[:90]
                if root:
                    preview(root, None, "设备提示", status)
        time.sleep(0.025 if registered else 0.5)
