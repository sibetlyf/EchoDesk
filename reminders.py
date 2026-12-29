"""Bounded local reminder parsing. No inferred owner or deadline from another item."""
import re
DAY=r'(?:大后天|后天|明天|今天|今晚|明早|明晚|(?:下周|本周|周|星期)[一二三四五六日天]|(?:\d{4}年)?\d{1,2}月\d{1,2}[号日])'
HOUR=r'(?:(?:上午|早上|中午|下午|晚上)?\s*(?:\d{1,2}|[一二三四五六七八九十两]{1,3})(?:[点时](?:半|\d+分)?|[:：]\d\d))'
HEAD=re.compile(r'(?P<when>(?:'+DAY+r')?\s*(?:'+HOUR+r')?)(?:的话)?[，,\s]*(?:请|帮我|记得)?提醒我\s*(?:要)?')
MARK=re.compile(r'(?:第\s*[一二三四五六七八九十0-9]+\s*(?:件事|件|项|条|个|点)?[：:、，,。\s]*|(?:^|(?<=[,，。；;、办做：:\s]))(?:[（(]?[0-9一二三四五六七八九十]{1,2}(?:[）)、]|[.．](?!\d)|[：:](?!\d)|[，,]))\s*)')
NO=re.compile('不用|不要|别再|不必|无需|别提醒|取消|不需要|暂不|假如|如果|例如|比如|不是|不要再|不再|是否|不想|不打算')
MEETING = re.compile(r'(?:在|参加)?(腾讯会议|飞书会议|钉钉会议|移动会议)(?:的|会议号为?)?\s*(\d{6,12})(?:这个|的)?(?:会议|会)?(?:上)?(?:开会|参会)?')

def meeting_title(text):
    m = MEETING.fullmatch(text.strip(' ，,。'))
    return f'参加{m[1]}（会议号 {m[2]}）' if m else text

def parse(text):
    m=HEAD.search(text)
    if not m or NO.search(text[:m.start()+1]) or re.search('别$|不$|取消$',text[:m.start()]) or re.search('[?？]|吗[。！]?$|如果|假如',text):return []
    rest=text[m.end():].strip(' :：，,')
    if NO.match(rest):return []
    rest=re.sub(r'(?<!\d)([1-9])([.．])(?=[^\d])',r' \1\2',rest) if re.search(r'(?<!\d)1[.．](?!\d).*?2[.．](?!\d)',rest) else rest
    marks=list(MARK.finditer(rest))
    if marks and not m['when'].strip() and re.match(HOUR,rest):marks=[]
    if len(marks)>1:
        intro=rest[:marks[0].start()]
        parts=[rest[a.end():b.start() if b else None] for a,b in zip(marks,marks[1:]+[None])]
    else:
        intro=''
        parts=re.split(r'[；;、\n]|(?:然后|还有|接着|最后再|再帮我)',rest)
        if len(parts)==1 and len(re.findall('[，,]',rest))>=2:parts=re.split('[，,]',rest)
    common=m['when'].strip()
    if not common:
        when=re.search(DAY+r'(?:'+HOUR+r')?|'+HOUR,intro or parts[0])
        common=when[0] if when else ''
    result=[]
    for p in parts:
        p=p.strip(' ，,。；;、:：!！')
        p=re.sub(r'^(?:(?:还要|帮我|提醒我|记得|要)\s*)+','',p)
        d=re.match(DAY,p);p=p[d.end():].lstrip() if d else p
        h=re.match(HOUR,p);p=p[h.end():].lstrip() if h else p
        when=(d[0] if d else re.sub(HOUR,'',common) if h else common)+(h[0] if h else '')
        p=p.strip(' ，,。；;、:：!！')
        if not p or NO.match(p) or p in ('办','做','以下事项','这几件事','处理','办三件事'):continue
        p=meeting_title(p)
        if (p,when) not in result:result.append((p,when))
    return result
from functools import lru_cache

@lru_cache(maxsize=8)
def compiled(dictionary):
    rules={}
    for line in dictionary.splitlines():
        key,sep,val=line.partition('=')
        if sep and key.strip() and val.strip():rules[key.strip()]=val.strip()
    if not rules:return None,{}
    pattern='|'.join(re.escape(k) for k in sorted(rules,key=len,reverse=True))
    return re.compile(pattern),rules

def correct(text,dictionary):
    pattern,rules=compiled(dictionary)
    return pattern.sub(lambda m:rules[m[0]],text) if pattern else text
