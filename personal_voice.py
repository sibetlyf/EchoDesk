"""One local, explicitly enrolled voice. Never reads speaker ID vectors or meeting tracks."""
import io, threading, hashlib, re
import numpy as np
import soundfile as sf
import win32crypt
import pyaudiowpatch as pa
from scipy.signal import resample_poly
import packs
from runtime_paths import MODEL_HOME

lock=threading.Lock()
_tts=None
script="大家好，我们先核对本周交付进度。"

def schema(c):
    c.execute("create table if not exists personal(id integer primary key check(id=1),ref blob not null,created text default(datetime('now','localtime')))")

def ready():
    return all(packs.model_store.size(MODEL_HOME/p)==v["size"] for p,v in packs.specs["voice"].items())

def encode(samples,rate):
    stream=io.BytesIO()
    sf.write(stream,samples,rate,format='WAV',subtype='PCM_16')
    return stream.getvalue()

def enroll(c,raw,consent):
    if consent!='own-local' or len(raw)>4_000_000:raise ValueError('需要本人授权及独立录制的短样本')
    with sf.SoundFile(io.BytesIO(raw)) as f:
        if f.format!='WAV' or not 16000<=f.samplerate<=96000 or f.channels>2 or not 3<=f.frames/f.samplerate<=15:
            raise ValueError('请完整朗读指定台词，保持在 3 到 15 秒')
        x=f.read(dtype='float32',always_2d=True).mean(axis=1)
        if not np.isfinite(x).all() or np.mean(abs(x)>.015)<.08 or np.mean(abs(x)>.99)>.02:
            raise ValueError("音量太小或破音，请调整麦克风距离重录")
        ref=encode(resample_poly(x,24000,f.samplerate),24000)
    encrypted=win32crypt.CryptProtectData(ref,'EchoDesk-own-voice-1',None,None,None,1)
    c.execute("insert or replace into personal(id,ref) values(1,?)",(encrypted,))

def synth(db,text):
    global _tts
    if not 1<=len(text.strip())<=110:raise ValueError('请将回复控制在 110 字以内')
    if not lock.acquire(timeout=1):raise ValueError('正在合成上一条语音')
    try:
        with db() as c:row=c.execute('select ref from personal').fetchone()
        if not row:raise ValueError('请先单独授权并录制本人声音')
        if _tts is None:
            import sherpa_onnx as so
            if not ready() or not all(packs.model_store.verified(MODEL_HOME/p,v) for p,v in packs.specs['voice'].items()):
                raise ValueError('请在设置中导入完整的 EchoDesk-voice.echomodel')
            root=MODEL_HOME/'zipvoice'
            config=so.OfflineTtsZipvoiceModelConfig(**{k:str(root/v) for k,v in dict(
                encoder='encoder.int8.onnx',decoder='decoder.int8.onnx',tokens='tokens.txt',lexicon='lexicon.txt',
                vocoder='vocos_24khz.onnx',data_dir='espeak-ng-data').items()})
            _tts=so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(zipvoice=config,num_threads=3)))
        ref=win32crypt.CryptUnprotectData(row[0],None,None,None,1)[1]
        x,rate=sf.read(io.BytesIO(ref),dtype='float32')
        result=_tts.generate(text,script,x,rate,1.,4)
        with db() as c:
            if not c.execute("select 1 from personal where ref=?",(row[0],)).fetchone():raise ValueError('声音授权已变更')
        samples=np.asarray(result.samples,dtype='float32')
        if not np.isfinite(samples).all() or not .25<len(samples)/result.sample_rate<45:raise ValueError('合成无效，请重录样本')
        return encode(samples,result.sample_rate)
    finally:lock.release()

def cables(audio):
    host=audio.get_host_api_info_by_type(pa.paWASAPI)['index']
    for i in range(audio.get_device_count()):
        d=audio.get_device_info_by_index(i)
        if d['hostApi']==host and d['maxOutputChannels'] and re.search(r'\bCABLE[- A-D]*Input\b|Virtual Audio Cable|VB-Audio Virtual Cable',d['name'],re.I):
            yield dict(id=hashlib.sha256((str(i)+d['name']).encode()).hexdigest()[:16],name=d['name'],index=i,rate=int(d['defaultSampleRate']),channels=min(d['maxOutputChannels'],2))

def routes():
    with pa.PyAudio() as audio:return list(cables(audio))

def output(wav,target,valid):
    x,sr=sf.read(io.BytesIO(wav),dtype='float32')
    with pa.PyAudio() as audio:
        dev=next((d for d in cables(audio) if d['id']==target),None)
        if not dev:raise ValueError('指定的虚拟线路已断开，已取消')
        data=np.repeat(resample_poly(x,dev['rate'],sr)[:,None],dev['channels'],axis=1)
        block=dev['rate']//20
        stream=audio.open(format=pa.paInt16,channels=dev['channels'],rate=dev['rate'],output=True,output_device_index=dev['index'],frames_per_buffer=block)
        try:
            for i in range(0,len(data),block):
                if not valid():raise ValueError('授权或会话发生变化，已停止')
                stream.write((data[i:i+block].clip(-1,1)*30000).astype('<i2').tobytes())
        finally:stream.close()
