"""Offline meeting facts, retrieval and action candidates."""

import re
from digest import decision_state, FINAL_CLAUSE, DOUBT
from difflib import SequenceMatcher

TIME = re.compile(
    r"(?:\d{4}[-年/])?\d{1,2}[-月/]\d{1,2}日?|(?:下周|本周|周|星期)[一二三四五六日天末]|下周|本周|明早|今晚|今天|明天|后天|月底|本月底|本周末"
)
CLOCK = re.compile(
    r"(?:上午|下午|中午|晚上|傍晚|早上)?\s*(?:\d{1,2}|[一二三四五六七八九十两]{1,3})(?:[:：]\d\d|[点时](?:半|\d+分)?)"
)
VERB = r"负责|跟进|完成|提交|整理|交付|安排|发送|补充|补交|准备|落实|检查|确认一下|同步|更新|联系|修复|提供|发给|汇总|处理|推进|执行|交给|输出"
ACTION = re.compile(
    r"我来|我会|我将|请.{0,8}(?:"
    + VERB
    + r")|待办|需要|务必|记得|负责|跟进|任务|(?:^|\s)(?:"
    + VERB
    + r")|\b(?:todo|action item|will|please)\b",
    re.I,
)
ISSUE = re.compile(
    r"风险|异常|故障|阻塞|延期|推迟|问题|缺少|待定|待确认|未定|不能|无法|取消|撤回|撤销|否决|作废|推翻|不再采用|尚未|谁来|[？?]|risk|blocked",
    re.I,
)
METRIC = re.compile(
    r"\d+(?:\.\d+)?\s*(?:[%％万亿元人台份个天款套]|毫秒|小时|分钟|用户)|百分之|预算|目标|上线|发布|成本|重点|关键"
)
NAME = re.compile(
    r"(?:^|由|请|交给|，)\s*([\u4e00-\u9fff]{2,4}?|[A-Za-z]{2,20})\s*(?=来负责|负责|跟进|在|于|今天|明天|后天|下周|周[一二三四五日六]|提交|整理|完成|提供|处理|准备|修复|联系)"
)


def facts(text, speaker="", continuation=False):
    from reminders import parse
    reminders = parse(text)
    if reminders:
        for title, due in reminders:
            yield "待办", title, speaker, due
        return
    # Split only independent assignments. Keep a conditional clause attached to its condition.
    if not re.search("如果|假如|除非|待批准|若是",text):
        text=re.sub(r"[，,](?=(?:请|由)?(?:[\u4e00-\u9fff]{2,4}|[A-Za-z]{2,15})(?:负责|跟进|来负责))","；",text)
    if not DOUBT.search(text):
        text=FINAL_CLAUSE.sub("；",text)
    for phrase in re.split(r"(?<=[。！？；;!?])|[\r\n]+", text):
        phrase = phrase.strip(" ，")
        if not phrase:
            continue
        deadline=re.split(r'改到|改为|改成|延至|调整到|调整为|提前到|推迟到|顺延到',phrase)[-1]
        day, hour = TIME.search(deadline), CLOCK.search(deadline)
        due = " ".join(m.group().strip() for m in (day, hour) if m)
        blocked = re.search(
            r"否决|提议|尚无|未达成|待定|没决定|还没有|未通过|是否|能否|可否|打算|拟议|可能|考虑中|了吗|吗[。！]?$|撤回|取消|不再|不用|暂无|暂缓|暂不|无法|不会|不要|不能|不负责|不需要|无需|尚未|还没|未完成|未决定|未确认|如果|假如|若是|待批准|已完成|已提交|已经(?!决定|确定|敲定|确认)|是否|建议|考虑|谁来|待确认|[？?]",
            phrase,
        )
        actionable = ACTION.search(phrase) or (due and re.search(VERB, phrase))
        planned = due and re.search(r'(?:工作|安排|任务|计划|继续).{0,24}(?:训练|评估|筛选|对比|比较|验证)', phrase)
        extra = continuation and re.match(r'^(还有|另外|接着|然后).{1,45}(?:评估|筛选|对比|比较|验证)', phrase)
        if (planned or extra) and not re.search('不|没|从未|无需|已|过了|原定|原计划',phrase):
            actionable = True
        if actionable and not blocked:
            from editorial import clean, filler_owner
            candidate = re.sub(r"^(?:请|由|交给)\s*", "", clean(phrase))
            candidate = re.sub(r"^(?:在|于)?(?:" + TIME.pattern + r")", "", candidate)
            candidate = re.sub(r"^(?:" + CLOCK.pattern + r")", "", candidate).lstrip(
                "在于前之前 ，"
            )
            match = NAME.search(candidate)
            owner = match.group(1) if match else ""
            if (
                filler_owner(owner) or re.match(VERB, owner)
                or owner.startswith(
                    (
                        "我们",
                        "大家",
                        "本次",
                        "本周",
                        "下周",
                        "今天",
                        "明天",
                        "周五",
                        "关于",
                    )
                )
                or owner
                in (
                    "需要",
                    "项目",
                    "我们",
                    "大家",
                    "今天",
                    "明天",
                    "下周",
                    "本周",
                    "计划",
                    "会议",
                    "我会",
                    "我来",
                    "我将",
                    "请你",
                )
            ):
                owner = ""
            if re.search(r"我来|我会|我将|我负责|(?:^|[，,])我(?!们)[^，。]{0,13}(?:负责|提交|完成|安排|整理|交付|跟进|处理|准备|修复|联系|提供|确认)", phrase):
                owner = speaker
            yield "待办", phrase, owner, due
        if ISSUE.search(phrase) or re.search(r"尚无|没决定|未通过|未达成|是否|能否|可否|吗[。！]?$",phrase):
            yield "风险与未决", phrase, "", ""
        elif decision_state(phrase) == "confirmed" and not blocked:
            yield "决议", phrase, "", ""
        elif METRIC.search(phrase) or re.search(
            r"关键|重点|注意|核心|优先|结论|方案|目标|计划|数据|客户|需求|进度|里程碑",
            phrase,
        ):
            if len(phrase) >= 6:
                yield "关键信息", phrase, "", ""


def terms(text):
    text = re.sub(
        r"请问|刚才|我们|什么|怎么|哪些|有没有|谁来|是谁|多少|什么时候|会议|帮我|一下",
        " ",  # Keep a boundary so retrieval tokens exist in the original text.
        text.lower(),
    )
    return set(re.findall(r"(?=([\u4e00-\u9fff]{2}))", text)) | set(
        re.findall("[a-z0-9]+", text)
    )


def fuse(lists, k=60):
    # Adapted from FrigadeHQ/yogurt app/src/main/library/vectors.ts (MIT).
    scores = {}
    for ranking in lists:
        for rank, key in enumerate(ranking, 1):
            scores[key] = scores.get(key, 0) + 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)


def search(rows, query):
    tokens = terms(query)
    scores = {}
    for row in rows:
        value = (row["text"] + " " + row["title"] + " " + row["speaker"]).lower()
        overlap = len(terms(value) & tokens)
        exact = query.lower() in value
        if exact or overlap:
            scores[row["id"]] = (
                overlap + 10 * exact,
                SequenceMatcher(None, query, value).ratio(),
            )
    ranked = fuse([sorted(scores, key=lambda key: -scores[key][i]) for i in (0, 1)])
    by_id = {row["id"]: row for row in rows}
    return [by_id[key] for key in ranked[:12]]


def related_action(c, mid, line, speaker, text, due):
    """Link an explicit correction or missing deadline to one unambiguous recent draft."""
    if not speaker:
        return False
    withdrawn = bool(re.search("撤回|时间待定|期限待定|无法承诺|时间另定", text))
    if not due and not withdrawn:
        return False
    latest = c.execute(
        """
        select i.* from items i join lines l on l.id=i.line
        where l.m=? and i.kind='待办' and i.owner=? and i.state='待核对'
          and i.id not in (select id from human_items) and l.id<? and l.id in (select id from lines where m=? and id<? order by id desc limit 8)
    """,
        (mid, speaker, line, mid, line),
    ).fetchall()

    def keywords(content):
        content = TIME.sub("", CLOCK.sub("", content))
        return terms(
            re.sub(
                VERB + "|之前|时间|结果|我来|我会|下午|上午|晚上|这个|项目|期限",
                " ",
                content,
            )
        )

    def subject(value):
        value=TIME.sub('',CLOCK.sub('',value)).replace(speaker,'')
        return re.sub(VERB+r'|改到|改为|调整到|改成|推迟到|截止日期|时间|期限|我来|我会|我|之前|[前的从，。\s]','',value)
    shared = keywords(text)
    topic=subject(text)
    def same(item):
        if not keywords(item['text']) & shared:return False
        prior=subject(item['text'])
        # A shared generic suffix (e.g. 测试报告) cannot establish project identity.
        return len(prior)>=2 and len(topic)>=2 and (prior in topic or topic in prior)
    matches = [item for item in latest if same(item)]
    if len(matches) != 1:
        return False
    item = matches[0]
    if not withdrawn and item["due"] and not re.search("改到|改为|改成|调整为|调整到|提前到|顺延到",text):
        return False
    c.execute(
        "update items set due=?,evidence=? where id=?",
        ("" if withdrawn else due, line, item["id"]),
    )
    return True
