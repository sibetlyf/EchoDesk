"""Pinned local ASR catalog. Download staging never becomes a usable model."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from collections import deque
import json
import threading
import shutil
import subprocess
import sys
import requests
from runtime_paths import ROOT,MODEL_HOME

BASE = MODEL_HOME
from functools import lru_cache
VAD_META = json.loads((ROOT / 'optional.json').read_text('utf8'))['speech']['vad.onnx']

@lru_cache(maxsize=8)
def _valid_vad(path, modified):
    return verified(path, VAD_META)

def vad_path():
    for path in (ROOT/'builtin/vad.onnx', ROOT/'models/vad.onnx', BASE/'vad.onnx'):
        try:
            if _valid_vad(path, path.stat().st_mtime_ns):
                return path
        except OSError:
            continue
    return None

CATALOG = json.loads((ROOT / "asr_models.json").read_text("utf8"))
guard = threading.Lock()
jobs = {}
lock = threading.Semaphore(2)


def size(path):
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return 0


def verified(p, f):
    if size(p) != f["size"]:
        return False
    h = hashlib.sha256() if len(f["hash"]) == 64 else hashlib.sha1()
    if len(f["hash"]) == 40:
        h.update(f"blob {f['size']}\0".encode())
    with p.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest() == f["hash"]


def ready(key):
    if key == "sensevoice":
        return all(size(BASE / f) > 0 for f in ("tokens.txt", "model.int8.onnx"))
    if key not in CATALOG:
        return False
    root = BASE / key
    return (
        (root / "ready").is_file()
        and (root / "ready").read_text("utf8") == CATALOG[key]["url"]
        and all(size(root / f["name"]) == f["size"] for f in CATALOG[key]["files"])
    )


def list_models():
    result = [
        dict(
            id="sensevoice",
            name="SenseVoice Small",
            size=239233841,
            state="ready" if ready("sensevoice") else "missing",
        )
    ]
    for k, spec in CATALOG.items():
        name = (
            "Paraformer 中文"
            if k.startswith("paraformer")
            else "Whisper " + k.split("-")[1].title()
        )
        total = sum(x["size"] for x in spec["files"])
        root = BASE / k
        done = sum(
            max(size(root / f["name"]), size(root / (f["name"] + ".part")))
            for f in spec["files"]
        )
        with guard:
            j = jobs.get(k, {}).copy()
        if j.get("state") == "ready":
            j = {}
        result.append(
            dict(
                id=k,
                name=name,
                size=total,
                done=done,
                state="ready"
                if ready(k)
                else j.get("state", "paused" if done else "available"),
                error=j.get("error", ""),
            )
        )
    return result


def ranged_transfer(url, tmp, total, stop):
    # Bound memory and keep a contiguous prefix on disk even when chunks arrive out of order.
    chunk = 1024 * 1024

    def fetch(start):
        end = min(start + chunk, total) - 1
        if stop.is_set():
            return None
        with requests.get(
            url,
            headers={"Range": f"bytes={start}-{end}"},
            stream=True,
            timeout=(10, 18),
        ) as r:
            if r.status_code == 200:
                return None
            r.raise_for_status()
            if (
                r.status_code != 206
                or r.headers.get("Content-Range") != f"bytes {start}-{end}/{total}"
            ):
                raise ValueError("下载分段与预期范围不符")
            data = bytearray()
            for block in r.iter_content(65536):
                if stop.is_set():
                    return None
                data.extend(block)
                if len(data) > end - start + 1:
                    raise ValueError("文件大小不符")
            if len(data) != end - start + 1:
                raise requests.ConnectionError("short range")
            return data

    offsets = iter(range(size(tmp), total, chunk))
    with ThreadPoolExecutor(max_workers=6) as workers, tmp.open("ab") as out:
        pending = deque()
        for start in offsets:
            pending.append(workers.submit(fetch, start))
            if len(pending) == 6:
                break
        while pending and not stop.is_set():
            part = pending.popleft().result()
            if part is None:
                return False
            out.write(part)
            start = next(offsets, None)
            if start is not None:
                pending.append(workers.submit(fetch, start))
    return True


def transfer(root, url, f, stop):
    path = root / f["name"]
    if verified(path, f):
        return
    tmp = root / (f["name"] + ".part")
    parallel = f["size"] >= 8 * 1024 * 1024
    original=url
    for attempt in range(5):
        url=original.replace('https://huggingface.co/','https://hf-mirror.com/') if attempt==0 else original
        if stop.is_set():
            return
        n = size(tmp)
        if n >= f["size"]:
            if verified(tmp, f):
                tmp.replace(path)
                return
            tmp.unlink()
            n = 0
        try:
            if parallel and attempt < 4:
                parallel = ranged_transfer(url + f["name"], tmp, f["size"], stop)
                if stop.is_set():
                    return
                if parallel:
                    if verified(tmp, f):
                        tmp.replace(path)
                        return
                    tmp.unlink()
                    raise ValueError("模型校验未通过，请重试")
                n = size(tmp)
            headers = {"Range": f"bytes={n}-"} if n else {}
            with requests.get(
                url + f["name"], headers=headers, timeout=(12, 35), stream=True
            ) as r:
                r.raise_for_status()
                if r.status_code == 206:
                    if not r.headers.get("Content-Range", "").startswith(f"bytes {n}-"):
                        raise ValueError("服务端返回的文件范围有误")
                elif r.status_code == 200:
                    n = 0
                else:
                    raise ValueError("下载服务器响应异常")
                with tmp.open("ab" if n else "wb") as out:
                    for block in r.iter_content(256 * 1024):
                        if stop.is_set():
                            return
                        if out.tell() + len(block) > f["size"]:
                            raise ValueError("文件大小不符")
                        out.write(block)
            if verified(tmp, f):
                tmp.replace(path)
                return
            if size(tmp) >= f["size"]:
                tmp.unlink()
                raise ValueError("模型校验未通过，请重试")
        except (requests.RequestException,ValueError) as exc:
            if url!=original:
                if isinstance(exc,ValueError):tmp.unlink(missing_ok=True)
                continue
            if isinstance(exc,ValueError):raise
            if attempt == 4:
                raise ValueError("连接模型仓库失败，请检查网络后继续下载") from exc
            stop.wait(1 + attempt)
    raise ValueError("文件不完整，请继续下载")


def install(key, job):
    stop = job["stop"]
    with lock:
        root = BASE / key
        spec = CATALOG[key]
        try:
            if stop.is_set():
                return
            root.mkdir(exist_ok=True)
            pending = sum(
                f["size"]
                - min(
                    f["size"],
                    max(size(root / f["name"]), size(root / (f["name"] + ".part"))),
                )
                for f in spec["files"]
            )
            if shutil.disk_usage(BASE).free < pending + 512 * 1024 * 1024:
                raise ValueError("可用磁盘空间不足")
            job.update(state="downloading")
            for f in spec["files"]:
                transfer(root, spec["url"], f, stop)
                if stop.is_set():
                    return
            job.update(state="checking")
            proc = subprocess.run(
                ([sys.executable,"--validate-asr",key] if getattr(sys,"frozen",False) else [sys.executable,"-X","utf8",str(ROOT / "model_store.py"),key]),
                cwd=ROOT,
                capture_output=True,
                timeout=120,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if proc.returncode:
                raise ValueError("本机引擎未通过加载检查")
            if not stop.is_set():
                (root / "ready").write_text(spec["url"], "utf8")
                job.update(state="ready")
        except Exception as exc:
            job.update(
                state="error",
                error=str(exc)[:130]
                if isinstance(exc, ValueError)
                else "文件写入或引擎检查失败",
            )
        finally:
            if stop.is_set() and not ready(key):
                job.update(state="paused")


def manage(key, op):
    if key not in CATALOG or op not in ("install", "pause"):
        raise ValueError("不支持的模型或操作")
    with guard:
        j = jobs.get(key)
        if j and j["thread"].is_alive():
            if op == "pause":
                j["stop"].set()
                j.update(state="pausing")
            return
        if op == "pause" or ready(key):
            return
        j = jobs[key] = dict(stop=threading.Event(), state="queued")
        j["thread"] = threading.Thread(target=install, args=(key, j), daemon=True)
        j["thread"].start()


if __name__ == "__main__":
    import speech

    key = sys.argv[1]
    if key not in CATALOG:
        raise ValueError(key)
    model = speech.load_asr(key, "auto")
    stream = model.create_stream()
    stream.accept_waveform(16000, speech.np.zeros(16000, dtype="float32"))
    model.decode_stream(stream)
