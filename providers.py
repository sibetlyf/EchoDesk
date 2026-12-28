"""Stateless text transports. Never replay credentials across a redirect."""
import requests

CLOUD = {
    "ali": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "volcano": "https://ark.cn-beijing.volces.com/api/v3",
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com",
    "anthropic": "https://api.anthropic.com/v1",
}
PATHS = {"chat": "/chat/completions", "responses": "/responses", "anthropic": "/messages"}


def protocol(provider, value=None):
    choices = {"anthropic": ("anthropic",), "compatible": tuple(PATHS),
               "openai": ("responses", "chat")}.get(provider, ("chat",))
    if value is None:
        return choices[0]
    if value not in choices:
        raise ValueError("请选择该服务支持的接口协议")
    return value


def endpoint(root, mode):
    root = root.rstrip("/")
    for name, suffix in PATHS.items():
        if root.endswith(suffix):
            if name != mode:
                raise ValueError("接口路径与协议不匹配")
            return root
    return root + PATHS[mode]


def generate(cfg, system, prompt, limit, timeout):
    mode = protocol(cfg["provider"], cfg.get("protocol"))
    url = endpoint(cfg["endpoint"], mode)
    data = dict(model=cfg["model"])
    headers = {}
    key = cfg.get("_key")
    if mode == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if key:
            headers["x-api-key"] = key
        data.update(system=system, messages=[dict(role="user", content=prompt)], max_tokens=limit)
    else:
        if key:
            headers["Authorization"] = "Bearer " + key
        if mode == "responses":
            data.update(input=prompt, instructions=system, max_output_tokens=limit, store=False)
        else:
            data.update(messages=[dict(role="system", content=system), dict(role="user", content=prompt)], stream=False)
            data["max_completion_tokens" if cfg["provider"] == "openai" else "max_tokens"] = limit
    try:
        r = requests.post(url, headers=headers, json=data, timeout=(5, timeout), allow_redirects=False)
        if r.status_code != 200:
            raise ValueError(f"模型服务返回 HTTP {r.status_code}，请检查地址、模型与密钥")
        obj = r.json()
        if mode == "chat":
            choice = obj["choices"][0]
            if choice.get("finish_reason") in ("length", "content_filter") or choice["message"].get("refusal"):
                raise ValueError("模型拒绝回答或输出被截断")
            text = choice["message"]["content"]
        elif mode == "responses":
            if obj.get("status", "completed") != "completed" or obj.get("error"):
                raise ValueError("模型未完成回答")
            text = obj.get("output_text") or "\n".join(
                b["text"] for m in obj["output"] if m.get("type") == "message"
                for b in m["content"] if b.get("type") == "output_text")
        else:
            if obj.get("stop_reason") in ("max_tokens", "refusal", "tool_use"):
                raise ValueError("模型未完成回答")
            text = "\n".join(b["text"] for b in obj["content"] if b.get("type") == "text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("模型未返回文本")
        return text.strip()
    except (requests.RequestException, KeyError, IndexError, TypeError, AttributeError, UnicodeError):
        raise ValueError("模型连接失败或响应格式不匹配，请在设置中测试连接") from None
