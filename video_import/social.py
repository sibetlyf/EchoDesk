import re,json,requests
from urllib.parse import urlsplit,urljoin
from .reference import Extractor
from yt_dlp.utils import js_to_json,traverse_obj
from .full import allowed
MOBILE='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
def dy(id):
 url=f'https://www.iesdouyin.com/share/video/{id}/'
 with requests.Session() as c:
  c.trust_env=False
  r=c.get(url,headers={'User-Agent':MOBILE,'Referer':'https://www.douyin.com/'},timeout=12,allow_redirects=False)
  m=re.search(r'window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*;?\s*</script>',r.content.decode('utf8'),re.S)
  if not m:raise ValueError('抖音未返回公开分享详情')
  item=Extractor._find_douyin_item(json.loads(m[1]))
  if not item or str(item.get('aweme_id'))!=id:raise ValueError('没有匹配到对应作品')
  return item
def douyin(url):
 i=urlsplit(url).path.strip('/').split('/')[-1];x=dy(i);video=x['video']
 links=Extractor._url_list(video.get('play_addr'))
 for u in links:
  if urlsplit(u).netloc=='aweme.snssdk.com' and u.startswith('https://aweme.snssdk.com/aweme/v1/'):
   with requests.get(u,headers={'User-Agent':MOBILE,'Referer':'https://www.douyin.com/'},stream=True,timeout=15,allow_redirects=False) as r:
    u=r.headers.get('Location','')
  if allowed(u):return ((x.get('desc') or '抖音视频')[:145],float(video.get('duration',0))/1000,u,MOBILE)
 raise ValueError('抖音分享页没有可访问的 HTTPS 视频流')
