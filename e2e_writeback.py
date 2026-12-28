"""Explicit local test, child process owns the only permitted destination."""

import sys
import subprocess
import time

if __name__ == "__main__" and "--child" in sys.argv:
    import tkinter as tk

    import os
    root = tk.Tk()
    print(os.getpid(),flush=True)
    root.title("回声 · 跨进程输入自检")
    field = tk.Entry(root, width=50)
    field.pack()
    root.after(300, field.focus_force)

    def check():
        if field.get() == sys.argv[-1]:
            print("verified", flush=True)
            root.destroy()
        else:
            root.after(100, check)

    root.after(200, check)
    root.after(9000, root.destroy)
    root.mainloop()
elif __name__ == "__main__":
    import app
    import desktop_voice as voice
    from pathlib import Path

    sample = Path("../meeting-ref/openasr/fixtures/zh_sample.wav")
    samples = app.mono(*app.sf.read(sample, dtype="float32"))
    text = app.transcribe(samples, "zh", "")
    assert "公园" in text
    child = subprocess.Popen(
        [sys.executable, "-X", "utf8", __file__, "--child", text],
        stdout=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    # Windows venv redirectors can launch a second process for the actual interpreter.
    editor_pid=int(child.stdout.readline())
    print("editor launched",flush=True)
    for _ in range(65):
        time.sleep(0.1)
        target = voice.target()
        if target and target[2] == editor_pid:
            time.sleep(0.45)
            target = voice.target()
            if target and target[2] == editor_pid:
                print('target verified',flush=True)
                import dsh_bridge
                dsh_bridge.authorized('write_selection',lambda: voice.type_unicode(target,text))
                break
    out = child.communicate(timeout=12)[0]
    assert b"verified" in out, out
    print("ASR to independent Tk editor exact match", len(text))
