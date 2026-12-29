"""Optional offline CT-Transformer. Never extract archive-supplied paths."""
import hashlib,os,tarfile,tempfile,threading,requests
from pathlib import Path
from runtime_paths import MODEL_HOME

NAME='sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12-int8.tar.bz2'
URL='https://github.com/k2-fsa/sherpa-onnx/releases/download/punctuation-models/'+NAME
SHA='c0d5aa5f8eeb686032345e180bedf39319dc2e0556781c6264bcadba8328a6e1'
SIZE=64717756
model_path=MODEL_HOME/'ct-transformer.int8.onnx'
_lock=threading.Lock()
_install=threading.Lock()
_instance=None
_status={'active':False,'received':0,'error':''}

def status():
    return dict(_status,ready=model_path.is_file(),size=SIZE)

def install(chunks):
    model_path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=model_path.parent) as tmp:
        archive=Path(tmp)/'archive'
        checksum=hashlib.sha256()
        with archive.open('wb') as out:
            for chunk in chunks:
                if out.tell()+len(chunk)>SIZE:raise ValueError('模型体积不符')
                checksum.update(chunk)
                out.write(chunk)
                _status['received']=out.tell()
        if checksum.hexdigest()!=SHA:raise ValueError('请选择完整的官方 int8 标点模型压缩包，校验失败')
        target=Path(tmp)/'model'
        with tarfile.open(archive,'r:bz2') as package:
            for member in package:
                if member.isfile() and member.name.endswith('.onnx') and member.size<180000000:
                    with package.extractfile(member) as src,target.open('wb') as dest:
                        import shutil
                        shutil.copyfileobj(src,dest)
                    break
            else:raise ValueError('未找到标点模型')
        os.replace(target,model_path)

def start(stream=None):
    if not _install.acquire(False):raise ValueError('正在安装，请稍候')
    _status.update(active=True,received=0,error='')
    def run():
        try:
            if stream is not None:
                install(iter(lambda:stream.read(262144),b''))
            else:
                with requests.get(URL,stream=True,timeout=(8,30)) as r:
                    r.raise_for_status()
                    install(r.iter_content(262144))
        except Exception as exc:
            _status['error']=str(exc) if isinstance(exc,ValueError) else '获取失败，请使用离线包导入'
        finally:
            _status['active']=False
            _install.release()
    if stream is not None:run()
    else:threading.Thread(target=run,daemon=True).start()
    return status()

def restore(text):
    global _instance
    if not model_path.is_file() or len(text)<6 or len(text)>1800 or any(ch in text for ch in '，。！？；'):return text
    with _lock:
        import sherpa_onnx as so
        if _instance is None:
            config=so.OfflinePunctuationConfig()
            config.model.ct_transformer=str(model_path)
            _instance=so.OfflinePunctuation(config)
        return _instance.add_punctuation(text)
