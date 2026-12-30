"""Written minutes derived from cited speech. Never modify the transcript."""
import re
from reminders import parse

LEAD = re.compile(r'^(?:(?:然后呢?|呃+|嗯+|额+(?=[，,])|还有(?=这|那|就是|，)|就是|所以就|那个(?=[，,]))[，,\s]*)+')
PLAN = re.compile(r'^(明天|今天|后天|下周[一二三四五六日]?|本周)的(?:工作|安排|任务)(?:大概|主要)?(?:就是|是)[，,\s]*(.*)')
PROTECTED = re.compile(r'[a-zA-Z0-9_.%]+|[零一二三四五六七八九十百千万亿两]+|明天|今天|后天|周|上午|下午|不|未|无|否|没|取消|暂停|撤回|拒绝|待定|建议|希望|可能|考虑|拟|预计|计划|如果|除非|决定|确认|同意|完成|通过|已|将|[？?]')

def valid_due(due,text):
    if not due:
        return True
    # A duration or degree modifier isn't a wall-clock reading.
    if re.fullmatch(r'[一1]点',due) and re.search(r'[一1]点(?:儿|点|时间|空|东西|问题|想法|建议|细节|意见|变化|精力|钱)',text):
        return False
    return True

def filler_owner(name):
    return name in ('我','你','我们','咱们','你们','大家','他们','他','她','然后','然后呃','还有','就是','那个','这个','所以','另外','明天上午','明天下午')

def clean(text):
    s = LEAD.sub('', text.strip())
    s = re.sub(r'^(?:我觉得吧|怎么说呢|是这样的|是这样子的)[，,]\s*', '', s)
    s = re.sub(r'^(?:咱们|我们)这边(?=需要|计划|负责|准备)', '我们', s)
    s = re.sub(r'(?<=，)(?:呃+|嗯+|那个|就是说)[，,]\s*', '', s)
    s = re.sub(r'(?<=，)然后再(?=进行|对比|提交|整理|确认)', '再', s)
    s = re.sub(r'^(?:这边|我这边)(?=需要|计划|准备|负责)', '我' if s.startswith('我') else '', s)
    s = re.sub(r'(?:就)?麻烦(?:你|大家)(?:帮我)?(?=整理|提交|修复|核对|跟进|评估|更新|提供|发送)', '请', s)
    s = re.sub(r'(?<=整理|提交|核对|修复|评估|完成|更新|提供|发送|检查|确认)一下(?=吧?[。！，,]|$)', '', s)
    if '提醒我' in s:
        s = re.sub(r'吧(?=。?$)', '', s)
    s = re.sub(r'(?<=[，,就是吧])(?:呃+|嗯+)[，, ]*', '', s)
    s = re.sub(r'[，,]然后(?:呢)?[，, ]*', '，', s)
    return s or text.strip()

def useful(text):
    s = re.sub(r'[\s，,。！.!、]', '', clean(text))
    if re.fullmatch(r'(?:hello|hi|喂|你好|试音|测试麦克风|听得到吗|123|一二三)+', s, re.I):
        return False
    if re.fullmatch(r'我就?|这个|那个|就是这个|然后呢?|呃+|嗯+|大家好|好的?', s):
        return False
    if re.search(r'(?:然后我|，我|[，,]然后|[，,]然后和.{1,20}的)[。！]?$', text):
        return False
    if re.fullmatch(r'是.{1,12}用的[一二三四五六七八九十\d]+种(?:方法|方案)', s):
        return False
    return True

def written(text, task=False):
    s = clean(text)
    reminders = parse(s) if '提醒我' in s else []
    if len(reminders) == 1:
        title, due = reminders[0]
        return title if task else due + title + '。'
    plan = PLAN.match(s)
    if plan and plan[2]:
        work = re.sub(r'^就(?=继续)', '', plan[2]).rstrip('。')
        work = re.sub(r'^(继续)?在(?:那|这)?([^，,。]{1,26}模型)上训练', r'\1训练\2', work)
        work = re.sub(r'，包括([A-Za-z][\w.+-]*)$', r'（涉及 \1）', work)
        return work if task else plan[1] + '计划' + work + '。'
    s = re.sub(r'^(?:我这边|我)(?:来|负责|会|将)(?=整理|提交|修复|核对|跟进|评估|完成|更新|提供|发送)', '', s) if task else s
    s = re.sub(r'(?:很多种|好多种)(方法|方案)就?不是那么的?work', r'多种\1效果不理想', s, flags=re.I)
    s = re.sub(r'^这?([一二三四五六七八九十\d]+种方案)的结合吧，(?:包括)?', r'考虑结合\1，', s)
    s = re.sub(r'给(?:这个|那个)?([^，,。]{1,20}?)做筛选，看看?哪个效果比较好',
               lambda m: '对比' + m[1].replace('的模型','模型') + '的效果并筛选', s)
    if task and s.startswith('考虑结合') and '，对比' in s:
        s = s.split('，',1)[1]
    return s.rstrip('。') if task and s != text else s

def summaries(draft, lines):
    """Only allow deletion of a bounded spoken preamble and punctuation changes,
    or intact clauses with all critical tokens retained. No new names or claims."""
    source = {str(row['id']): row['text'] for row in lines}
    result = {}
    for key, sentence in re.findall(r'^\s*[-*]?\s*\[(\d{1,12})\]\s*([^\n]{1,160})$', draft, re.M):
        raw = source.get(key)
        if not raw or not useful(raw):
            continue
        sentence = sentence.strip()
        base = written(raw)
        if PROTECTED.findall(sentence) != PROTECTED.findall(base):
            continue
        if re.search('如果|除非|只有|假如|只要|前提|否则|一旦|若|才会|之后|之前|的话', base):
            continue
        clauses = re.split('[，,。；;]', base.strip('。'))
        if sentence.strip('。') in (base.strip('。'), *clauses) and len(sentence) >= 5:
            result[key] = sentence
    return result

def continues_plan(c, mid, key, track, start, speaker, text):
    """Permit a follow-on candidate, never inherit the previous deadline."""
    from analysis_engine import facts
    if not speaker or speaker == '未识别' or not re.match('^(还有|另外|接着|然后).{1,45}(评估|筛选|对比|比较|验证)', text):
        return False
    previous = c.execute("""select speaker,track,text,stop from lines where m=? and (start,id)<(?,?)
        order by start desc,id desc limit 1""", (mid,start,key)).fetchone()
    if not previous or previous['speaker'] != speaker or previous['track'] != track:
        return False
    return 0 <= start-previous['stop'] <= 12*16000 and any(
        k=='待办' and d for k,_,_,d in facts(previous['text']))

def refresh_drafts(c, mid):
    """Repair untouched spoken plans on explicit regeneration, without creating events."""
    from analysis_engine import facts
    import focus_items
    for row in c.execute("select * from lines where m=? order by start,id", (mid,)):
        text = row['text']
        plan = PLAN.match(clean(text))
        reminder = parse(text) if '提醒我' in text else []
        extra = continues_plan(c,mid,row['id'],row['track'],row['start'],row['speaker'],text)
        if not (plan or extra or len(reminder)==1):
            continue
        existing = list(c.execute("""select i.*,i.id in (select id from human_items) edited
            from items i where line=? and kind='待办'""",(row['id'],)))
        if not existing and (plan or extra) and not re.search('改为|改成|变更|转交|改由',text):
            speaker = row['speaker'] or ''
            owner_hint = '' if speaker.startswith('发言人 ') or speaker=='未识别' else speaker
            for kind, title, owner, due in facts(text,owner_hint,continuation=extra):
                if kind=='待办':
                    focus_items.put(c,mid,row['id'],kind,title,owner,due)
        for item in existing:
            if item['edited'] or item['state']!='待核对' or item['evidence'] or item['text'] not in text:
                continue
            title = written(item['text'],task=True)
            due = item['due']
            if len(reminder)==1:
                title,when = reminder[0]
                due = due or when
            owner = '' if filler_owner(item['owner']) else item['owner']
            if title:
                c.execute("update items set text=?,due=?,owner=? where id=?",(title,due,owner,item['id']))
