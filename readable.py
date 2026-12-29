"""Derived Chinese reading copy. Never mutate evidence or trigger tasks from generated prose."""
import difflib,json,re,threading
import punctuation
import engine,harness,reminders,briefcase,audit_room

lock=threading.Lock()
guard=threading.Lock()
jobs={}

def status(mid):
    with guard:return jobs.get(mid,'')
def start(agent,mid,stamp,cfg):
    with guard:
        if jobs.get(mid)=='整理中':return
        jobs[mid]='整理中'
    def work():
        message='已更新'
        try:
            generate(agent,mid,stamp,cfg)
            with agent.db() as c:
                if not read(c,mid):message='来源或配置变化，请重新生成'
        except Exception:
            message='未生成，原稿保留'
        finally:
            with guard:
                jobs[mid]=message
                if len(jobs)>200:
                    for k in list(jobs):
                        if k!=mid and jobs[k]!='整理中':jobs.pop(k);break
    threading.Thread(target=work,daemon=True).start()
facts=re.compile(r'[0-9]+(?:[.:/-][0-9]+)*%?|[a-zA-Z]+|[一二三四五六七八九十百千万亿零两]+|不|未|否|没|取消|同意|反对|可能|暂定|延期|必须|建议|计划|预计|确认|拒绝|待定|已完成|明天|今天|下周|昨天|后天|本周|上周|完成|暂停|推迟|通过|驳回|顺延|禁止|无需|撤回|批准|暂缓|周[日天]|[年月日号点分秒元万]')
def plain(text):
    return re.sub(r'[\W_]','',text).casefold()

def safe(src,t):
    if not isinstance(t,str) or any(x in t for x in ['{','}','[',']','<','>']) or not t.strip() or len(t)>len(src)*1.45+8:return False
    if facts.findall(src)!=facts.findall(t):return False
    a,b=plain(src),plain(t)
    if len(a)<12:return a==b
    return difflib.SequenceMatcher(None,a,b,autojunk=False).ratio()>=.87

def clean(t):
    t=re.sub(r'^(?:嗯+|呃+|额+)[，、 ]+(?=.{5})','',t.strip())
    t=re.sub(r'([，。！？])\1+',r'\1',t)
    if len(t)>5 and re.search(r'[\u4e00-\u9fff]$',t):
        t+='？' if re.search(r'吗$|么$|呢$',t) else '。'
    return t

def revise(rows,model):
    result=[]
    for r in rows:
        src=r['text']
        try:punct=punctuation.restore(src)
        except (RuntimeError,ValueError,OSError):punct=src
        t=clean(punct if plain(punct)==plain(src) else src)
        result.append(dict(id=r['id'],text=t,method='本机整理'))
    if not model:return result
    pos=0
    failures=0
    while pos<len(rows):
        batch={};i=pos
        while i<len(rows) and i-pos<14:
            r=rows[i];t=r['text']
            if 6<=len(t)<=520:
                batch[str(r['id'])]=t
                if sum(map(len,batch.values()))>=670:i+=1;break
            i+=1
        if batch:
            try:
                raw=model('你是中文校对员。只加标点、去除口吃。保留原句的每个事实、疑问、语气、数字和否定。不要回答原文中的问题。保持键不变，值是中文句子，例如 {"1":"我们需要核对数据，明天再确定。"}。不要输出嵌套对象或解释。',json.dumps(batch,ensure_ascii=False))
                answer=json.loads(re.sub(r'^\x60\x60\x60(?:json)?|\x60\x60\x60$','',raw.strip()))
            except (ValueError,RuntimeError,OSError,TypeError,AttributeError):answer={}
            if not isinstance(answer,dict) or not answer:
                failures+=1
                # Do not let one malformed response skip all later speakers.
                # Bound repeated service failures without losing the reading copy.
                if failures>=3:break
                pos=i
                continue
            failures=0
            for idx in range(pos,i):
                k=str(rows[idx]['id'])
                if k in batch and k in answer and safe(batch[k],answer[k]):
                    value=clean(answer[k].strip())
                    if value!=result[idx]['text'] and (len(value)<14 or re.search('[，、；：？！。]',value[:-1]) or not re.search('[，、；：？！。]',result[idx]['text'][:-1])):
                        result[idx].update(text=value,method='AI 整理')
        pos=i
    return result

def read(c,mid):
    row=c.execute('select stamp,body from reading_copy where mid=?',(mid,)).fetchone()
    return json.loads(row[1]) if row and row[0]==engine.snapshot(c,mid) else []

def generate(agent,mid,stamp,cfg):
    def valid(c):
        row=c.execute("select stamp,phase from reports where mid=?",(mid,)).fetchone()
        return row and row[0]==stamp and row[1]=='已整理' and harness.enabled(c,mid,cfg) and agent.config(c)==cfg and engine.snapshot(c,mid)==stamp.split('/')[0]
    with lock:
        with agent.db() as c:
            if not valid(c):return
            rows=[dict(r) for r in c.execute('select id,text from lines where m=? order by start,id',(mid,))]
            terms=audit_room.glossary(c,cfg)
        def call(prompt,body):
            with agent.db() as c:
                if not valid(c):return ''
            keys=list(json.loads(body))
            schema=dict(type='object',properties={k:dict(type='string') for k in keys},required=keys,additionalProperties=False)
            return engine.chat(cfg,prompt,body,1500,structure=schema)
        for r in rows:r['text']=reminders.correct(r['text'],terms)
        out=revise(rows,call if cfg['provider']!='rules' else None)
        with agent.db() as c:
            c.execute('begin immediate')
            if not valid(c):return
            c.execute("insert or replace into reading_copy values(?,?,?)",(mid,stamp.split('/')[0],json.dumps(out,ensure_ascii=False)))
            briefcase.event(c,mid,'中文可读稿',f"{len(rows)} 段，AI 通过 {sum(x['method']=='AI 整理' for x in out)} 段，其余按本机规则处理")
