"""Optional on-device chat models served by the workspace's Ollama instance."""

import threading
import json
import shutil
import engine

PRESETS = {"qwen2.5:1.5b": 1.0, "qwen2.5:3b": 1.9, "qwen2.5:7b": 4.7, "gemma3:4b": 3.4}
guard = threading.Lock()
jobs = {}


def inventory():
    with guard:
        snapshot = {key: j.copy() for key, j in jobs.items()}
    rows = []
    for name, gb in PRESETS.items():
        family, tag = name.split(":")
        path = engine.MODELS / "manifests/registry.ollama.ai/library" / family / tag
        job = snapshot.get(name, {})
        if not job.get("busy") and path.is_file():
            job = dict(ready=True, status="已安装")
        rows.append(dict(name=name, gb=gb, **job))
    return rows


def pull(name):
    def publish(**changes):
        with guard:
            jobs[name].update(**changes)

    try:
        if shutil.disk_usage(engine.MODELS).free < (PRESETS[name] + 1) * 10**9:
            raise ValueError("磁盘空间不足")
        engine.start_model()
        with engine.requests.post(
            engine.BUNDLED + "/api/pull",
            json={"model": name, "stream": True},
            timeout=(5, 120),
            allow_redirects=False,
            stream=True,
        ) as response:
            response.raise_for_status()
            for raw in response.iter_lines():
                if not raw:
                    continue
                data = json.loads(raw)
                if data.get("error"):
                    message=str(data['error']).lower()
                    if 'timeout' in message or 'connect' in message:raise ValueError('模型仓库连接超时，请检查网络，重试可复用已下载分层')
                    if 'space' in message:raise ValueError('磁盘空间不足')
                    if 'certificate' in message:raise ValueError('模型仓库证书校验失败，请检查代理或系统时间')
                    raise ValueError('Ollama 拉取未完成，请检查模型仓库连接或导入离线包')
                if data.get("status") == "success":
                    publish(status="已安装", ready=True)
                    return
                if data.get("total"):
                    publish(
                        status=f"下载分层 {min(100,int(100*data.get('completed',0)/data['total']))}%"
                    )
                elif data.get("status", "").startswith("verifying"):
                    publish(status="校验中")
        raise ValueError("模型拉取未完成，请重试")
    except Exception as e:
        publish(status=str(e) if type(e) is ValueError else "下载失败，请检查 Ollama 和网络",busy=False)
    finally:
        publish(busy=False)


def install(name):
    if name not in PRESETS:
        raise ValueError("不支持该语言模型")
    with guard:
        if any(x["busy"] for x in jobs.values()):
            raise ValueError("请等待当前语言模型下载完成")
        jobs[name] = dict(busy=True, status="连接 Ollama…")
        threading.Thread(target=pull, args=(name,), daemon=True).start()
