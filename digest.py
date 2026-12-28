"""Local extractive summaries. All indexes refer to the original, unfiltered input."""
import re

COMMIT = re.compile(
    r"决定|决议|达成一致|批准|敲定|一致同意|正式通过|表决通过|拍板|就这么定了|"
    r"最终(?:方案是|确定|采用|选择|确认|改为|定为|结论)|确认采用|确定(?:采用|选择|执行)|"
    r"\b(?:we agreed to|we decided to|approved)\b", re.I)
WITHDRAW = re.compile(r"撤回|撤销|作废|取消|推翻|否决|不再采用|不予批准|\brevoked\b", re.I)
DOUBT = re.compile(
    r"是否|能否|可否|谁来|[?？]|吗[。！]?$|如果|假如|除非|一旦|可能|希望|建议|提议|拟议|"
    r"打算|考虑|预计|计划决定|再决定|待定|待确认|待批准|尚无|暂无|暂缓|待讨论|要不要|尚未|还没|未能|拒绝|并未|不予通过|没有做|决定权|决定因素|何时|请批准|请确认|征求|是不是|再议|"
    r"(?:未|不|没|没有|无法|不能|无需|并非|不是|反对)(?:能|做出|作出|正式|最终|已|要|予以)?"
    r"(?:决定|决议|批准|达成|定了|确定|同意|确认|敲定|通过|采用|撤回|取消|撤销|作废)|"
    r"\b(?:not|never|if|might|proposed)\b", re.I)
HISTORY = re.compile(r"上次|上回|此前|上周|上期|上场会议|之前的决定|原先决定")
SIGNAL = re.compile(r"关键|核心|结论|总结|因此|原因|重点|目标|建议|负责|必须|风险|阻塞|进度|完成|问题|\d+(?:%|万|元|人|天)")
FILLER = re.compile(r"(?:嗯|好[的吧]?|哦|对|行|收到|谢谢大家|谢谢|明白|是的|大家好|啊|ok|okay|yes|yeah)+")
BOUNDARY = re.compile(r"^(?:接下来|下面|下一个(?:话题|议题)|最后我们|第[一二三四五六七八九十\d]+[章节部分点、])")
SUBJECT = re.compile(r"(?:方案|选项|版本|计划|项目)[a-z0-9]+|[a-z0-9]+(?:方案|版本|项目)|《[^》]+》", re.I)


def normalized(text):
    return re.sub(r"[\s，,。！!；;：:、？?]+", "", text.casefold())


FINAL_CLAUSE = re.compile(r"[，,]\s*(?=(?:但|现在|本次)?(?:最终决定|最终确认|最终采用|最终改为|正式决定|一致同意))")


def decision_state(text):
    """Classify a single statement. An unaccepted proposal cannot revoke a decision."""
    if DOUBT.search(text) or re.search(r"尚待|有待|暂未|准备批准|待决定|待审|尚不|不确定|明天再|还需|没能|不予采纳",text):
        return "open"
    if WITHDRAW.search(text):
        return "withdrawn"
    if HISTORY.search(text):
        return "history"
    if COMMIT.search(text) and not re.search(r"未通过|不通过|不批准|不同意|暂不|不再|不用|不能|别再|不要|无法", text):
        return "confirmed"
    return "other"


def timeline(texts):
    """Track explicit reversals by object, never guessing between ambiguous subjects."""
    active = {}
    by_text = {}
    stale = set()
    for i, text in enumerate(texts):
        for sentence in re.split(r"(?<=[。！？；;!?])|[\r\n]+", FINAL_CLAUSE.sub("；", text) if not DOUBT.search(text) else text):
            state = decision_state(sentence)
            if state not in ("confirmed", "withdrawn"):
                continue
            token = normalized(sentence)
            if state == "withdrawn":
                objects = set(SUBJECT.findall(token))
                matches = [k for k, old in active.items() if objects.intersection(SUBJECT.findall(old))]
                if not objects:
                    target = re.sub(r"撤回|撤销|取消|推翻|否决|作废|刚才的?|原来的?|之前的?|这项|决议|决定|安排|采用", "", token)
                    matches = [k for k, old in active.items() if len(target) >= 3 and target in old]
                    if not target and re.search(r"决议|决定", token) and (len(active)==1 or (active and "刚才" in token)):
                        matches = [next(reversed(active))]
                if len(matches) == 1:
                    stale.add(matches[0])
                    by_text.pop(active.pop(matches[0]), None)
                continue
            if token in by_text:
                stale.add(i)
                continue
            if i in active:
                by_text.pop(active[i], None)
            active[i] = token
            by_text[token] = i
    return set(active), stale.difference(active)


def highlights(texts, limit, preferred=(), exclude=()):
    """Prioritize quotes by meaning and model votes, spreading picks across the timeline."""
    if not texts or limit <= 0:
        return []
    confirmed, stale = timeline(texts)
    skip = stale.union(exclude)
    votes = {i: rank for rank, i in reversed(list(enumerate(preferred)))}
    best = {}
    for i, text in enumerate(texts):
        token = normalized(text)
        if not token or i in skip or FILLER.fullmatch(token):
            continue
        rank = (i in confirmed, i in votes, -votes.get(i, 0), bool(SIGNAL.search(text)),
                len(token) >= 9, -i)
        if token not in best or rank > best[token][0]:
            best[token] = (rank, i)
    ranked = [i for _, i in sorted(best.values(), reverse=True)]
    buckets = {}
    for i in ranked:
        buckets.setdefault(i * limit // len(texts), i)
    selected = set([i for i in ranked if i in confirmed][-limit:])
    for i in list(buckets.values()) + ranked:
        if len(selected) >= limit:
            break
        selected.add(i)
    return sorted(selected)


def video_digest(cues):
    """Chapter boundaries use pauses, explicit topic shifts and a bounded time window."""
    texts = [str(cue.get("text") or "").strip() for cue in cues]
    confirmed, stale = timeline(texts)
    def point(i):
        return {"index": i, "text": texts[i]}

    picks = highlights(texts, 5)
    chapters = []
    starts = []
    previous = None
    for i, cue in enumerate(cues):
        if not texts[i] or FILLER.fullmatch(normalized(texts[i])):
            continue
        at = float(cue["start"])
        span = at - float(cues[starts[-1]]["start"]) if starts else 0
        if (not starts or span >= 360 or (span >= 30 and
                (at - previous >= 12 or BOUNDARY.search(texts[i]))) or i - starts[-1] >= 180):
            starts.append(i)
        previous = float(cue.get("end") or at)
    for start, stop in zip(starts, starts[1:] + [len(cues)]):
        omit = [i - start for i in range(start, stop) if i in stale]
        indices = [start + i for i in highlights(texts[start:stop], 4, exclude=omit)]
        if not indices:
            continue
        title = texts[indices[0]].split("。")[0]
        chapters.append({"index": start, "title": title[:32] + ("…" if len(title) > 32 else ""),
                         "points": [point(i) for i in indices]})
    return {"overview": " ".join(texts[i] for i in picks),
            "highlights": [point(i) for i in picks],
            "chapters": chapters,
            "decisions": [point(i) for i in sorted(confirmed)[-3:]]}
