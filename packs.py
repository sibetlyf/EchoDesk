"""Optional model acquisition; VAD is bundled."""
from runtime_paths import ROOT,MODEL_HOME as home
import hashlib,json,shutil,threading,tempfile,tarfile,zipfile,requests
import model_store
specs=json.loads((ROOT/'optional.json').read_text('utf8'))
specs['vad']={'vad.onnx':specs['speech']['vad.onnx']}
names={'voice':'本人授权拟声 · ZipVoice 中英双语','speech':'普通话与多语转写 · SenseVoice + VAD','people':'声纹与多人分离 · CAM++ + Pyannote','qwen':'本地纪要与问答 · Qwen 2.5 1.5B','whisper':'备用转写 · Whisper Tiny','vad':'内置语音断句 · VAD'}
hf='https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/'
gh='https://github.com/k2-fsa/sherpa-onnx/releases/download/'
urls={
 'vad.onnx':'https://raw.githubusercontent.com/fastrepl/anarlog/fc4b3fa/crates/vad/data/models/silero_v6.2.onnx',
 'speaker.onnx':gh+'speaker-recongition-models/3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx',
 'segmentation.onnx':gh+'speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2',
}
lock=threading.Lock()
state={'status':'','busy':False,'progress':0}
def inventory():
 return dict(**state,items=[dict(id=k,name=names[k],size=sum(m['size'] for m in v.values()),
   ready=all(model_store.size((model_store.vad_path() or home/p) if p=='vad.onnx' else home/p)==m['size'] for p,m in v.items())) for k,v in specs.items()])

def copy_checked(source,path,meta,offset=0,total=1):
 h=hashlib.sha256()
 n=0
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('wb') as f:
  while block:=source.read(1048576):
   n+=len(block)
   if n>meta['size']:raise ValueError('文件大小超出清单')
   h.update(block);f.write(block)
   state.update(progress=min(99,int((offset+n)*100/total)))
 if n!=meta['size'] or h.hexdigest()!=meta['hash']:raise ValueError('文件校验失败，请换用原始离线包')
def source(name,attempt):
 if name in ('model.int8.onnx','tokens.txt'):
  mirrors=['https://modelscope.cn/models/WEAAEW/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/master/',
           'https://modelscope.cn/models/burgess123/sherpa-onnx-SenseVoice-Small-onnx/resolve/master/',
           hf.replace('huggingface.co','hf-mirror.com'),hf]
  return mirrors[attempt%len(mirrors)]+name
 url=urls.get(name,hf+name)
 if attempt>=2:return url
 if url.startswith(gh):return ('https://gh-proxy.com/' if attempt==0 else 'https://ghproxy.net/')+url
 if attempt:return url
 if name=='vad.onnx':return 'https://cdn.jsdelivr.net/gh/fastrepl/anarlog@fc4b3fa/crates/vad/data/models/silero_v6.2.onnx'
 return url.replace('https://huggingface.co/','https://hf-mirror.com/')

def fetch(name,meta,path,offset,total,preferred='auto'):
 from urllib.parse import urlsplit
 import time
 limit=meta['size']
 path.parent.mkdir(exist_ok=True,parents=True)
 if path.is_symlink() or not path.resolve().is_relative_to(home.resolve()):raise ValueError('模型缓存路径异常')
 if model_store.verified(path,meta):return
 if model_store.size(path)>=limit:path.unlink()
 order={'auto':[0,1,2,3],'china':[0,1,0,1],'global':[3,2,3,2]}[preferred]
 if name not in ('model.int8.onnx','tokens.txt'):order=[0,1,2,0]
 for attempt,index in enumerate(order):
  url=source(name,index)
  host=urlsplit(url).hostname
  try:
   while True:
    pos=model_store.size(path)
    state.update(status=f'下载 {name} · {host} · {pos/1048576:.1f}/{limit/1048576:.1f} MiB',progress=min(99,int((offset+pos)*100/total)))
    archive=name=='segmentation.onnx'
    end=min(limit,pos+32*1048576)-1
    headers={'Accept-Encoding':'identity'}
    if not archive:headers['Range']=f'bytes={pos}-{end}'
    with requests.get(url,headers=headers,stream=True,timeout=(10,45)) as r:
     r.raise_for_status()
     if isinstance(getattr(r,'url',None),str):host=urlsplit(r.url).hostname or host
     if archive:
      with tarfile.open(fileobj=r.raw,mode='r|bz2') as tar:
       for member in tar:
        if member.isfile() and member.name.endswith('/model.onnx') and member.size==limit:
         with tar.extractfile(member) as stream:copy_checked(stream,path,meta,offset,total)
         return
      raise ValueError('分割模型版本不符')
     if r.status_code==200:
      if pos and attempt<3:raise requests.ConnectionError('range not supported')
      pos=0
      end=limit-1
     elif r.status_code!=206 or r.headers.get('Content-Range')!=f'bytes {pos}-{end}/{limit}':
      raise ValueError('服务器返回错误的分段')
     began=time.monotonic()
     with path.open('ab' if pos else 'wb') as out:
      for block in r.iter_content(131072):
       if out.tell()+len(block)>end+1:raise ValueError('下载超出文件范围')
       out.write(block)
       rate=(out.tell()-pos)/max(.01,time.monotonic()-began)
       eta=int((limit-out.tell())/rate) if rate else 0
       state.update(progress=min(99,int((offset+out.tell())*100/total)),
                    status=f'{name} · {host} · {out.tell()/1048576:.1f}/{limit/1048576:.1f} MiB · {rate/1048576:.1f} MiB/s · 约 {eta} 秒')
      if out.tell()!=end+1:raise requests.ConnectionError('short read')
    if end+1==limit:
     if model_store.verified(path,meta):return
     path.unlink()
     raise ValueError('文件校验失败')
  except (requests.RequestException,tarfile.TarError,EOFError,ValueError) as error:
   if isinstance(error,ValueError) and not isinstance(error,requests.RequestException):reason=str(error)
   elif isinstance(error,requests.HTTPError):reason='HTTP '+str(error.response.status_code)
   elif isinstance(error,requests.exceptions.SSLError):reason='证书验证失败'
   elif isinstance(error,requests.Timeout):reason='连接超时'
   else:reason='传输中断'
   detail=f'{name} · {host} · {reason}'
   if attempt==3:raise ValueError(detail+'，点击下载继续') from error
   state.update(status=detail+'，切换下载源')
   time.sleep(.3)


def acquire(key,z=None,preferred='auto'):
 entries=specs[key]
 total=sum(v['size'] for v in entries.values())
 if shutil.disk_usage(home).free<total+50000000:raise ValueError('模型目录可用空间不足')
 with tempfile.TemporaryDirectory(dir=home) as tmp:
  from pathlib import Path
  base=Path(tmp) if z else home/'.downloads'/key
  if not base.resolve().is_relative_to(home.resolve()):raise ValueError('模型路径异常')
  offset=0
  for name,meta in entries.items():
   path=base/name
   state.update(status='校验 '+name.split('/')[-1][:26])
   if z:
    if z.getinfo(name).file_size!=meta['size']:raise ValueError('模型与发布清单不符')
    with z.open(name) as file:copy_checked(file,path,meta,offset,total)
   elif name=='vad.onnx' and meta==model_store.VAD_META and model_store.vad_path():continue
   elif not model_store.verified(home/name,meta):
    fetch(name,meta,path,offset,total,preferred)
   offset+=meta['size']
  for name in sorted(entries,key=lambda n:('manifests/' in n or n.endswith('ready'))):
   dst=home/name
   if (base/name).is_file() and (z or not model_store.verified(dst,entries[name])):
    dst.parent.mkdir(exist_ok=True,parents=True)
    if not dst.resolve().is_relative_to(home.resolve()):raise ValueError('模型目录异常')
    (base/name).replace(dst)
  if not z:
   for name,meta in entries.items():
    file=base/name
    if file.is_file() and model_store.verified(home/name,meta):file.unlink()
   for folder in (base,base.parent):
    try:folder.rmdir()
    except OSError:pass
 state.update(status=names[key]+' 已可用',progress=100)

def begin():
 if not lock.acquire(False):raise ValueError('已有模型任务，请稍后重试')
 state.update(busy=True,status='正在检查组件…',progress=0)
def finish():
 state.update(busy=False);lock.release()
def upload(file):
 begin()
 try:
  with zipfile.ZipFile(file.stream) as z:
   if z.getinfo('key').file_size>24:raise ValueError('无效的模型包')
   key=z.read('key').decode()
   if key not in specs or set(z.namelist())!=set(specs[key])|{'key'}:raise ValueError('请选择对应版本的模型包')
   acquire(key,z)
  return key
 except Exception as e:
  state.update(status='模型导入失败')
  raise ValueError('模型包校验未通过，请核对版本和磁盘空间') from e
 finally:finish()
def download(key,preferred='auto'):
 if preferred not in ('auto','china','global'):raise ValueError('请选择有效下载源')
 if key not in ('speech','people','vad'):raise ValueError('不支持的组件')
 begin()
 def run():
  try:
   acquire(key,preferred=preferred)
  except Exception as e:state.update(status='获取失败 · '+(str(e)[:75] if isinstance(e,ValueError) else type(e).__name__))
  finally:finish()
 threading.Thread(target=run,daemon=True).start()

