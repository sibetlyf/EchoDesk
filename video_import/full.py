import sys,subprocess,threading,re,time,requests,os
from pathlib import Path
from urllib.parse import urlsplit,urljoin

import imageio_ffmpeg
from yt_dlp import YoutubeDL
domains=('.bilivideo.com','.bilivideo.cn','.nexitech.cn','.hdslb.com','.xhscdn.com','.douyinvod.com','.douyinpic.com','.bytecdn.cn','.googlevideo.com')
def allowed(u):
 p=urlsplit(u)
 return p.scheme=='https' and (p.hostname or '').endswith(domains) and p.port in (443,None) and not p.username
def meta(url):
 try:
  with YoutubeDL(dict(quiet=True,no_warnings=True,noplaylist=True,playlistend=1,enable_file_urls=False,ignoreconfig=True,socket_timeout=12,retries=1,ignore_no_formats_error=True)) as y:d=y.extract_info(url,download=False)
 except Exception as e:
  if 'cookies' in str(e).lower():raise ValueError('平台要求登录，请先登录抖音并重试。') from None
  raise ValueError('未能读取平台页面，请检查链接或登录。') from None
 formats=[x for x in d.get('formats',[]) if x.get('acodec')!='none' and x.get('protocol')=='https' and allowed(x.get('url',''))]
 if not formats:raise ValueError('未返回可用音轨，需登录或原链接已失效。')
 f=min(formats,key=lambda x:(x.get('vcodec')!='none',abs((x.get('abr') or 64)-64)))
 return d['title'],float(d.get('duration') or 0),f['url'],f.get('http_headers',{}).get('User-Agent','EchoDesk')
from contextlib import contextmanager
import tempfile
@contextmanager
def input_args(r,url,report,duration):
 if urlsplit(url).hostname!='www.xiaohongshu.com':
  yield ['-protocol_whitelist','pipe','-i','pipe:0']
  return
 with tempfile.TemporaryDirectory(prefix='echo19-') as tmp:
  path=Path(tmp)/'video.mp4'
  with path.open('wb') as f:
   for b in r.iter_content(512*1024):
    if not f.tell() and b[4:8]!=b'ftyp':raise ValueError('未返回完整 MP4 容器')
    if f.tell()+len(b)>2*1024**3:raise ValueError('视频超过临时文件限制，请改用本地文件')
    f.write(b)
    report('读取视频索引',0,duration)
  yield ['-protocol_whitelist','file','-f','mov','-enable_drefs','0','-i',str(path)]
def process(url,report=lambda *args:None,source=None):
 import speech
 title,duration,u,agent=source or meta(url)
 report('读取音轨',0,duration)
 with requests.Session() as client:
  client.trust_env=False
  for _ in range(6):
   if not allowed(u):raise ValueError('该媒体来源暂不支持，请使用本地文件。')
   r=client.get(u,headers={'Referer':url.split('?')[0],'User-Agent':agent},stream=True,allow_redirects=False,timeout=(10,35))
   if not r.is_redirect:break
   u=urljoin(u,r.headers['Location']);r.close()
  if r.status_code!=200:raise ValueError('未取得完整音轨，HTTP '+str(r.status_code))
  with r,input_args(r,url,report,duration) as args,subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-v','error',*args,'-vn','-ar','16000','-ac','1','-f','f32le','-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=0x08000000) as proc:
   failure=[]
   def feed():
    try:
     with proc.stdin:
      if args[-1]!="pipe:0":return
      for b in r.iter_content(131072):proc.stdin.write(b)
    except Exception:failure.append(True)
   thread=threading.Thread(target=feed,daemon=True);thread.start()
   cues=[];n=0
   try:
    while True:
     raw=proc.stdout.read(60*64000)
     if not raw:break
     data=speech.np.frombuffer(raw,dtype='<f4')
     for pos,part in speech.segments(data):
      for j in range(0,len(part),192000):
       sample=part[j:j+192000]
       if len(sample)<3200:continue
       t=speech.transcribe(sample,'zh',asr='paraformer-zh-2023-09-14')
       if len(t.strip('啊呃嗯哦唉 '))>=2:cues.append(dict(start=(n+pos+j)/16000,end=min(n+len(data),n+pos+j+len(sample))/16000,text=t))
     n+=len(data);report('整片转写',n/16000,duration)
    thread.join(timeout=5)
    if failure or thread.is_alive() or proc.wait(timeout=5)!=0:raise ValueError('音频解码中断，未保存残缺结果。')
   finally:
    if proc.poll() is None:proc.kill()
 actual=n/16000
 extra=4.5 if urlsplit(url).hostname=='www.douyin.com' else 0
 if not duration or not -max(2,duration*.003)<=actual-duration<=max(extra,2,duration*.003):raise ValueError(f'无法确认整片时长，解码 {actual:.1f} 秒，平台 {duration:.1f} 秒。')
 if not cues:raise ValueError('未检测到可用的语音，请核对音轨。')
 return dict(title=title,url=url if 'bilibili.com' in url else url.split('?')[0],source=f'本地转写 · 整片 {actual:.1f} 秒',cues=cues,decoded=actual,duration=duration)
