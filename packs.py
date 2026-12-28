"""Optional model acquisition; the installer contains no weights."""
from runtime_paths import ROOT,MODEL_HOME as home
import hashlib,json,shutil,threading,tempfile,tarfile,zipfile,requests
import model_store
specs=json.loads((ROOT/'optional.json').read_text('utf8'))
specs['vad']={'vad.onnx':specs['speech']['vad.onnx']}
names={'voice':'本人授权拟声 · ZipVoice 中英双语','speech':'普通话与多语转写 · SenseVoice + VAD','people':'声纹与多人分离 · CAM++ + Pyannote','qwen':'本地纪要与问答 · Qwen 2.5 1.5B','whisper':'备用转写 · Whisper Tiny','vad':'单独下载语音断句 · VAD'}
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
   ready=all(model_store.size(home/p)==m['size'] for p,m in v.items())) for k,v in specs.items()])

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
 url=urls.get(name,hf+name)
 if attempt>=2:return url
 if url.startswith(gh):return ('https://gh-proxy.com/' if attempt==0 else 'https://ghproxy.net/')+url
 if attempt:return url
 if name=='vad.onnx':return 'https://cdn.jsdelivr.net/gh/fastrepl/anarlog@fc4b3fa/crates/vad/data/models/silero_v6.2.onnx'
 return url.replace('https://huggingface.co/','https://hf-mirror.com/')

def acquire(key,z=None,attempt=0):
 entries=specs[key]
 total=sum(v['size'] for v in entries.values())
 if shutil.disk_usage(home).free<total+50000000:raise ValueError('模型目录可用空间不足')
 with tempfile.TemporaryDirectory(dir=home) as tmp:
  from pathlib import Path
  base=Path(tmp)
  offset=0
  for name,meta in entries.items():
   path=base/name
   state.update(status='校验 '+name.split('/')[-1][:26])
   if z:
    if z.getinfo(name).file_size!=meta['size']:raise ValueError('模型与发布清单不符')
    with z.open(name) as file:copy_checked(file,path,meta,offset,total)
   elif not model_store.verified(home/name,meta):
    state.update(status=('镜像下载 ' if source(name,attempt)!=urls.get(name,hf+name) else '原站下载 ')+name)
    with requests.get(source(name,attempt),stream=True,timeout=(10,55)) as r:
     r.raise_for_status()
     r.raw.decode_content=True
     if name=='segmentation.onnx':
      with tarfile.open(fileobj=r.raw,mode='r|bz2') as tar:
       for member in tar:
        if member.isfile() and member.name.endswith('/model.onnx') and member.size==meta['size']:
         with tar.extractfile(member) as f:copy_checked(f,path,meta,offset,total)
         break
       else:raise ValueError('未找到符合版本的分割模型')
     else:copy_checked(r.raw,path,meta,offset,total)
   offset+=meta['size']
  for name in sorted(entries,key=lambda n:('manifests/' in n or n.endswith('ready'))):
   dst=home/name
   if (base/name).is_file():
    dst.parent.mkdir(exist_ok=True,parents=True)
    if not dst.resolve().is_relative_to(home.resolve()):raise ValueError('模型目录异常')
    (base/name).replace(dst)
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
def download(key):
 if key not in ('speech','people','vad'):raise ValueError('不支持的组件')
 begin()
 def run():
  import time
  try:
   for attempt in range(3):
    try:
     acquire(key,attempt=attempt)
     return
    except (requests.RequestException,EOFError,tarfile.TarError,ValueError) as err:
     if isinstance(err,ValueError) and (attempt==2 or '空间' in str(err)):raise
     code=getattr(getattr(err,'response',None),'status_code',None)
     reason='HTTP '+str(code) if code else '连接中断或超时'
     if attempt==2:
      raise ValueError('模型源'+reason+'，请检查网络或导入对应离线包') from err
     state.update(status=reason+' · 正在重试 '+str(attempt+1)+'/2')
     time.sleep(1+attempt)
  except Exception as e:state.update(status='获取失败 · '+(str(e)[:75] if isinstance(e,ValueError) else type(e).__name__))
  finally:finish()
 threading.Thread(target=run,daemon=True).start()

