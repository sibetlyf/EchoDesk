from urllib.parse import urlsplit,urljoin,parse_qs
from .reference import Extractor
import json,re,requests
from . import full
def bili(ctx,url,lang):
    home='https://www.bilibili.com'
    bv=urlsplit(url).path.split('/')[2]
    num=int(parse_qs(urlsplit(url).query).get('p',['1'])[0])
    headers={'Referer':url,'Origin':home,'Accept':'application/json'}
    def req(endpoint,params):
        if ctx:
            resp=ctx.request.get(endpoint,params=params,headers=headers,timeout=12000,max_redirects=0)
            http=resp.status
        else:
            resp=requests.get(endpoint,params=params,headers=headers,timeout=12,allow_redirects=False)
            http=resp.status_code
        if http!=200:raise ValueError('B 站 '+urlsplit(endpoint).path[:23]+' HTTP '+str(http))
        obj=resp.json()
        if obj.get('code',0)!=0:raise ValueError('B 站接口返回 '+str(obj.get('code')))
        return obj
    api='https://api.bilibili.com/x/'
    import video_sources
    v=json.loads(video_sources._read(api+'web-interface/view?bvid='+bv))['data']
    if not 1<=num<=len(v['pages']):raise ValueError('分 P 不存在')
    p=v['pages'][num-1];cid=p['cid']
    title=v['title']+(' · '+p['part'] if len(v['pages'])>1 else '')
    reason=[]
    class Bili(Extractor):
        BILI_SUBTITLE_LANGUAGES=('zh-CN','zh-Hans','zh','ai-zh','ai-zh-CN','zh-TW','zh-Hant') if lang=='zh' else ('en','en-US','ai-en')
        @classmethod
        def _bili_headers(cls,unused):return headers
        @classmethod
        def _bilibili_get_json(cls,endpoint,params,h):
            for path in ['player/wbi/v2','player/v2']:
                try:
                    d=req(api+path,params)
                    sub=(d.get('data') or {}).get('subtitle') or {}
                    if sub.get('subtitles'):return d
                    reason.append('需要登录' if sub.get('need_login_subtitle') else '无可读字幕')
                except ValueError as e:reason.append(str(e))
            return player(ctx,url,cid) if ctx else {}
    t=Bili._bilibili_subtitle_track(bv,None,cid,None)
    if not t:raise ValueError('未取得目标字幕 · '+' / '.join(dict.fromkeys(reason or ['没有目标语言'])))
    link=t['url'];parts=urlsplit(link)
    if parts.scheme!='https' or not (parts.hostname or '').endswith(('.hdslb.com','.bilibili.com')):raise ValueError('不支持的字幕地址')
    raw=req(link,{})['body']
    if req(link,{}).get('body')!=raw:raise ValueError('重复读取的字幕不一致')
    rows=[dict(start=a['from'],end=a['to'],text=a['content']) for a in raw if a.get('content','').strip()]
    if not rows:raise ValueError('字幕轨为空')
    if max(c['end'] for c in rows)>p['duration']+max(3,p['duration']*.003):raise ValueError('字幕超出原片时长，可能已重新剪辑')
    return dict(title=title,url=url,source='B 站原生字幕 · '+t['language'],cues=rows,duration=p['duration'])


def red_html(url,html,ua):
    from yt_dlp.utils import js_to_json,traverse_obj
    i=urlsplit(url).path.rstrip('/').split('/')[-1]
    m=re.search(r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;?\s*</script>',html,re.S)
    if not m:raise ValueError('未返回小红书笔记详情')
    data=json.loads(js_to_json(m[1]))
    note=traverse_obj(data,('note','noteDetailMap',i,'note'))
    if not note:raise ValueError('未匹配到原笔记，请检查分享链接及可见范围')
    if note.get('type')=='normal':raise ValueError('这篇笔记是图文，没有视频')
    streams=traverse_obj(note,('video','media','stream',...,...))
    duration=traverse_obj(note,('video','media','video','duration'))
    for stream in streams:
        seconds=float(stream.get('duration') or 0)/1000 or float(duration or 0)
        if seconds<=0:continue
        for link in [stream.get('masterUrl'),*(stream.get('backupUrls') or [])]:
            if not link:continue
            link=re.sub('^http://','https://',link)
            if full.allowed(link):
                return ((note.get('title') or '小红书视频')[:145],seconds,link,ua)
    raise ValueError('笔记存在，未返回可用视频流')
def red(url):
    r=requests.get(url,timeout=12,allow_redirects=False)
    if r.is_redirect:raise ValueError('小红书跳转至错误页，请更新分享链接或使用平台窗口' if '/404' in r.headers.get('location','') else '小红书要求跳转，请使用平台窗口')
    return red_html(url,r.content.decode('utf8'),r.request.headers['User-Agent'])
def platform(ctx,site,url,lang):
    page=ctx.new_page()
    sources=set()
    def observe(response):
        if site!='小红书' or not full.allowed(response.url):return
        if response.status in (200,206) and response.headers.get('content-type','').split(';')[0] in ('video/mp4','audio/mp4') and response.request.frame==page.main_frame:
            sources.add(response.url)
    page.on('response',observe)
    try:
        page.goto(url,wait_until='domcontentloaded',timeout=24000)
        path=urlsplit(page.url).path
        if '/404' in path:raise ValueError('平台将该链接转至 404，请检查原分享链接')
        if 'login' in path:raise ValueError('请在平台窗口完成登录')
        if urlsplit(page.url).hostname!=urlsplit(url).hostname or urlsplit(url).path.rstrip('/').split('/')[-1] not in path:raise ValueError('页面已跳离目标作品')
        ua=page.evaluate('navigator.userAgent')
        if site=='小红书':
            try:return red_html(url,page.content(),ua)
            except ValueError as exc:why=str(exc)
        else:why='抖音未提供公开音轨'
        try:page.wait_for_function('()=>Array.from(document.querySelectorAll("video")).some(v=>v.duration>0 && v.currentSrc && v.offsetWidth)',timeout=9000)
        except Exception:raise ValueError(why)
        vs=page.locator('video:visible').evaluate_all('els=>els.map(v=>[v.currentSrc,v.duration])')
        if len(vs)!=1:raise ValueError('无法唯一确定视频')
        u,d=vs[0]
        if u.startswith('blob:') and len(sources)==1 and urlsplit(page.url).path==path:
            u=next(iter(sources))
        if not full.allowed(u):raise ValueError('播放器使用临时流，未提供可直接读取的公开音轨')
        return (page.title()[:145],d,u,ua)
    finally:page.close()



def player(ctx,url,cid):
    page=ctx.new_page()
    try:
        def match(r):
            p=urlsplit(r.url)
            return p.hostname=='api.bilibili.com' and p.path in ['/x/player/wbi/v2','/x/player/v2'] and parse_qs(p.query).get('cid')==[str(cid)] and r.status==200
        with page.expect_response(match,timeout=15000) as response:
            page.goto(url,wait_until='commit',timeout=14000)
        return response.value.json()
    except Exception:return {}
    finally:page.close()
