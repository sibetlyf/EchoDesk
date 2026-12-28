import json, re, threading, time, uuid
from urllib.parse import urlsplit, urljoin, parse_qs
from concurrent.futures import ThreadPoolExecutor
import video_sources, video_notes
from digest import video_digest
from . import portal

def tracks17(url,lang):
    from yt_dlp import YoutubeDL
    try:
        with YoutubeDL(dict(quiet=True,no_warnings=True,noplaylist=True,playlistend=1,ignoreconfig=True,socket_timeout=9,retries=0,ignore_no_formats_error=True)) as y:
            info=y.extract_info(url,download=False)
            for kind in ('subtitles','automatic_captions'):
                for code,tracks in (info.get(kind) or {}).items():
                    if not code.lower().startswith((lang,'ai-'+lang)):continue
                    for track in tracks:
                        if track.get('ext') not in ('vtt','srt','json'):continue
                        link=track.get('url','')
                        if not link.startswith('https://') or not (urlsplit(link).hostname or '').endswith(('.bilibili.com','.hdslb.com','.youtube.com','.xhscdn.com','.douyinvod.com')):continue
                        rows=video_notes.parse(video_sources._read(link))
                        if rows:return dict(title=info['title'],url=url.split('?')[0] if 'xiaohongshu.com' in url else url,source='平台字幕 · '+code,cues=rows)
    except Exception as exc:
        if 'cookies' in str(exc).lower():raise ValueError('平台要求有效会话，请在原站确认权限后导入本地文件。') from None
        raise ValueError('无法访问公开视频，请检查链接或导入本地材料。') from None
    if not info.get('formats'):raise ValueError('未取得公开视频，链接可能已失效或需登录。')
    raise ValueError('没有可公开读取的目标语言字幕，可选择自动导入整片或导入本地字幕。')
def media_digest(rows):
    d=video_digest(rows)
    if len(d['chapters'])==1 and len(rows)>=8 and rows[-1]['end']-rows[0]['start']>75:
        mid=(rows[0]['start']+rows[-1]['end'])/2
        cut=min(range(3,len(rows)-2),key=lambda i:abs(rows[i]['start']-mid)-min(6,rows[i]['start']-rows[i-1]['end']))
        chapters=[]
        for offset,part in [(0,rows[:cut]),(cut,rows[cut:])]:
            for ch in video_digest(part)['chapters']:
                ch['index']+=offset
                for point in ch['points']:point['index']+=offset
                chapters.append(ch)
        if chapters:d['chapters']=chapters
    for chapter in d['chapters']:
        points=chapter['points']
        if points:
            import re
            def score(item):
                s=item['text']
                return min(len(s),36)-sum(8 for t in ('这个','所以','然后','就是','那个','礼拜') if t in s)
            title=max(points,key=score)['text']
            chapter['title']=re.sub('^(啊|呃|嗯|我们|那么|这个|就是|所以)+','',title)[:18] or title[:18]
    return d

def check(url):
    p=urlsplit(url)
    if p.scheme!='https' or len(url)>2048 or re.search(r'[\s\\\x00-\x1f]',url):raise ValueError('仅接受单条 HTTPS 视频链接')
    sites={'www.xiaohongshu.com':r'/(?:explore|discovery/item)/[0-9a-f]{24}/?', 'www.bilibili.com':r'/video/BV[A-Za-z0-9]{10}/?', 'www.youtube.com':r'/watch','youtube.com':r'/watch','youtu.be':r'/[\w-]{11}','www.douyin.com':r'/video/\d+','www.w3.org':r'/WAI/perspective-videos/[\w-]+/?'}
    if p.netloc not in sites or not re.fullmatch(sites[p.netloc],p.path):raise ValueError('请使用哔哩哔哩 BV、YouTube、抖音、小红书或 W3C WAI 的视频原链接')
    if p.netloc.endswith('youtube.com') and not re.search(r'(?:^|&)v=[\w-]{11}(?:&|$)',p.query):raise ValueError('缺少视频编号')
    return p.netloc

def resolve18(text):
    import requests
    if re.fullmatch('BV[a-zA-Z0-9]{10}',text):return 'https://www.bilibili.com/video/'+text
    match=re.search(r'https://[^\s，。！？、<>“”]+',text)
    if not match:raise ValueError('请粘贴视频链接或 BV 号')
    url=match[0]
    for _ in range(4):
        p=urlsplit(url)
        if p.scheme!='https' or p.netloc not in ('b23.tv','v.douyin.com','xhslink.com','www.xhslink.com'):break
        with requests.Session() as s:
            s.trust_env=False
            with s.get(url,stream=True,allow_redirects=False,timeout=10) as r:
                if not r.is_redirect:raise ValueError('短链未提供原始地址，请复制原链接')
                url=urljoin(url,r.headers['Location'])
    p=urlsplit(url)
    if p.scheme=='https' and p.netloc in ('m.bilibili.com','bilibili.com'):url='https://www.bilibili.com'+p.path+('?'+p.query if p.query else '')
    if p.scheme=='https' and p.netloc in ('www.iesdouyin.com','www.douyin.com') and re.fullmatch(r'/share/video/\d+/?',p.path):url='https://www.douyin.com/video/'+p.path.strip('/').split('/')[-1]
    check(url)
    if urlsplit(url).netloc=='www.bilibili.com':
        part=parse_qs(p.query).get('p',['1'])[0]
        if not re.fullmatch('[1-9][0-9]{0,3}',part):raise ValueError('无效分 P')
        url='https://www.bilibili.com'+p.path.rstrip('/')+'?p='+part
    return url
def run(j,u,d,db):
 from . import full,social,adapters
 def update(stage,at=0,total=0):
    if j.get('cancel'):raise ValueError('已取消')
    j.update(stage=stage,at=round(at,1),total=round(total,1))
 try:
    update('解析链接')
    url=resolve18(u)
    site=portal.site_for(url)
    lang='en' if d.get('lang')=='en' else 'zh'
    update('检查字幕')
    result=source=None;why=''
    try:
        if d.get('session') and site and portal.command(site,'status')['open']:
            obj=portal.command(site,'read',url,lang)
            if isinstance(obj,dict):result=obj
            else:source=obj
        elif site=='哔哩哔哩':result=adapters.bili(None,url,lang)
        elif site=='抖音':source=social.douyin(url)
        elif site=='小红书':source=adapters.red(url)
        else:
            try:result=video_sources.fetch(url,lang)
            except ValueError:result=tracks17(url,lang)
    except (ValueError,TimeoutError) as e:why=str(e)[:140]
    if not result:
        if d.get('only'):raise ValueError(why or '未发现目标语言字幕，自动导入可转写原片')
        if lang!='zh':raise ValueError('请选择中文本地转写或导入其他语言字幕')
        if not source and site=='抖音':source=social.douyin(url)
        if not source and site=='小红书':raise ValueError(why or '未返回可用音轨')
        if not site:raise ValueError(why or '请导入本地字幕')
        result=full.process(url,update,source)
        result['reason']=why
    update('整理摘要与分节')
    rows=video_notes.normalize(result['cues'])
    if not rows:raise ValueError('未取得有效内容')
    result['cues']=rows;result['digest']=media_digest(rows)
    if not result['digest']['chapters']:raise ValueError('内容不足，无法生成章节')
    update('正在保存')
    saved=video_notes.save_import(db,result)
    j.update(stage='已完成',video=saved['id'],title=saved['title'],source=saved['source'],count=len(rows),chapters=len(result['digest']['chapters']),done=True)
 except ValueError as e:j.update(error=str(e)[:140],done=True)
 except Exception as e:j.update(error='未能读取 · '+type(e).__name__,done=True)


_jobs={}
_lock=threading.Lock()
_worker=ThreadPoolExecutor(1,thread_name_prefix='video')
def _process(key,url,options,db):
    job=_jobs[key]
    for attempt in range(2):
        run(job,url,options,db)
        if job.get('cancel') or attempt or not any(x in job.get('error','') for x in ('ConnectionError','Timeout','连接中断')):
            return
        job.pop('error',None)
        job.update(done=False,stage='网络中断，正在重试')
        time.sleep(1)

def handle(db,d):
    action=d.get('action')
    if action in ('status','login','close'):
        try:return portal.command(d['site'],action)
        except Exception:raise ValueError('无法打开平台窗口，请检查本机 Microsoft Edge') from None
    if action=='parts':
        url=resolve18(d['url'].strip())
        if check(url)!='www.bilibili.com':raise ValueError('请选择一个 B 站视频')
        bv=urlsplit(url).path.split('/')[2]
        parts=json.loads(video_sources._read('https://api.bilibili.com/x/web-interface/view?bvid='+bv))['data']['pages']
        return [{'label':p['part'],'url':url.split('?')[0]+'?p='+str(i+1)} for i,p in enumerate(parts)]
    with _lock:
        if action=='start':
            urls=list(dict.fromkeys(x.strip() for x in d.get('urls',[]) if isinstance(x,str) and x.strip()))
            if not 1<=len(urls)<=100 or any(len(x)>4096 for x in urls):raise ValueError('请每批导入 1 至 100 个视频')
            if sum(not j.get('done') for j in _jobs.values())+len(urls)>100:raise ValueError('请等待上一批完成')
            for u in urls:
                k=uuid.uuid4().hex
                _jobs[k]=dict(id=k,stage='排队中',created=time.time(),label='视频 '+str(len(_jobs)+1))
                _worker.submit(_process,k,u,{f:d.get(f) for f in ('session','lang','only')},db)
        elif action=='cancel':
            for j in _jobs.values():
                if not j.get('done'):j['cancel']=True
        elif action=='clear':
            for k in list(_jobs):
                if _jobs[k].get('done'):del _jobs[k]
        elif action!='jobs':raise ValueError('无效的视频操作')
        while len(_jobs)>200:del _jobs[next(k for k,j in _jobs.items() if j.get('done'))]
        return [j.copy() for j in _jobs.values()]
