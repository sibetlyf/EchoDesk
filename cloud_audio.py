"""Separate credential stores for transcription and synthesis."""
import speech_wire as wire
import io,requests,soundfile as sf,win32crypt
from urllib.parse import urlsplit
import re
def aliyun(url):
 return bool(re.fullmatch(r'wss://(?:dashscope\.aliyuncs\.com|[a-z0-9-]+\.cn-beijing\.maas\.aliyuncs\.com)/api-ws/v1/inference',url))
def setup(c):
 c.execute('create table if not exists tts_endpoint(id integer primary key,token blob)')
 c.execute('create table if not exists audio_endpoint(id integer primary key,token blob)')
def configure(c,cfg,old,data,save):
 if not cfg['cloudAudio']:
  if save:c.execute('delete from audio_endpoint')
  cfg.update(audioURL='',audioModel='',audioConsent=False,cloudDictation=False,cloudReview=False,audioAppId='')
  return
 url=cfg['audioURL'].strip()
 endpoint=urlsplit(url)
 if (not endpoint.hostname or endpoint.username or endpoint.password or endpoint.fragment or endpoint.query
    or '\\' in url or any(char.isspace() for char in url)
    or not (aliyun(url) or wire.volc(url)) and endpoint.scheme!='https' and not(endpoint.scheme=='http' and endpoint.hostname=='127.0.0.1')):
  raise ValueError('语音转写需要 HTTPS 或百炼、火山 WSS 完整地址')
 if not cfg['audioModel'].strip() or not data.get('audioConsent') is True:
  raise ValueError('请填写转写模型并单独授权发送会议语音')
 if cfg.get('cloudReview') and (not (aliyun(url) or wire.volc(url)) or '/plan/' in url):
  raise ValueError('文件复核请选择阿里百炼或火山标准语音地址')
 cfg.update(audioURL=url,audioConsent=True)
 value=data.get('audioToken','').strip()
 if (aliyun(url) or wire.volc(url)) and not value and (old.get('audioURL')!=url or not c.execute('select 1 from audio_endpoint').fetchone()):
  raise ValueError('请填写语音密钥')
 if save:
  if old.get('audioURL')!=url:c.execute('delete from audio_endpoint')
  if value:
   encrypted=win32crypt.CryptProtectData(value.encode(),'EchoDesk audio',None,None,None,1)
   c.execute('insert or replace into audio_endpoint values(1,?)',(encrypted,))
def private(c,cfg):
 if cfg.get('cloudAudio'):
  row=c.execute('select token from audio_endpoint where id=1').fetchone()
  cfg['_audioToken']=win32crypt.CryptUnprotectData(row[0],None,None,None,1)[1].decode() if row else ''
 return cfg
def transcribe(samples,cfg):
 if not cfg.get('cloudAudio') or not cfg.get('audioConsent'):raise ValueError('未启用语音上传')
 if streaming(cfg):
  return correct(dashscope(samples,cfg),cfg)
 wav=io.BytesIO()
 sf.write(wav,samples,16000,format='WAV',subtype='PCM_16')
 data={'model':cfg['audioModel'],'response_format':'json'}
 if cfg['language']!='auto':data['language']=cfg['language']
 headers={'Authorization':'Bearer '+cfg['_audioToken']} if cfg.get('_audioToken') else {}
 try:
  r=requests.post(cfg['audioURL'],headers=headers,data=data,files={'file':('speech.wav',wav.getvalue(),'audio/wav')},
                  allow_redirects=False,timeout=(5,22))
  if r.status_code!=200:raise ValueError('转写接口 HTTP '+str(r.status_code)+'，可切回本地模型补转录音')
  text=r.json()['text'].strip()
 except (requests.RequestException,KeyError,AttributeError) as e:
  raise ValueError('转写接口不可用，请检查地址和模型，可切回本地模型补转录音') from e
 return correct(text,cfg)

def correct(text,cfg):
 from reminders import correct as substitute
 return substitute(text,cfg['dictionary'])

def dashscope(samples,cfg):
 from meeting_stream import pcm
 text={}
 conn=None
 try:
  conn=wire.Recognition(cfg)
  for i in range(0,len(samples),1600):conn.send(pcm(samples[i:i+1600]))
  conn.finish()
  for _ in range(1024):
   done,parts=conn.read()
   for a,b,t,final in parts:
    if final:text[a]=t
   if done:return ''.join(text[k] for k in sorted(text)).strip()
  raise ValueError('服务未返回结束标识')
 except Exception as exc:raise ValueError('流式转写请求失败，请检查接口、密钥、地域及模型权限') from exc
 finally:
  if conn:conn.close()

def streaming(cfg):
 return bool(cfg.get('cloudAudio') and cfg.get('audioConsent') and (aliyun(cfg['audioURL']) or wire.volc(cfg['audioURL'])))

def dictate(samples,cfg):
 import speech
 if cfg.get('cloudDictation') and cfg.get('cloudAudio'):
  try:return transcribe(samples,cfg)
  except ValueError:
   if not speech.model_store.ready(cfg['dictationAsr']):raise
 # Dictation only. Keep speaker boundaries intact in the meeting path.
 import numpy as np
 pieces=[]
 for offset,part in speech.segments(samples,enhance=True):
  if pieces and offset-end<10500 and offset+len(part)-start<224000:
   pieces[-1]=np.concatenate([pieces[-1],np.zeros(min(4000,max(0,offset-end)),dtype=np.float32),part])
  else:
   start=offset
   pieces.append(part)
  end=offset+len(part)
 raw=''.join(speech.transcribe(x,cfg['language'],'',cfg['dictationAsr']) for x in pieces)
 return correct(raw,cfg)

def configure_tts(c,cfg,old,data,save):
 if not cfg.get('cloudTTS'):
  if save:c.execute('delete from tts_endpoint')
  cfg.update(ttsURL='',ttsVoice='',ttsModel='',ttsAppId='')
  return
 for key in ('ttsURL','ttsModel','ttsVoice'):
  cfg[key]=cfg[key].strip()
  if not cfg[key]:raise ValueError('请填写语音合成地址、模型及音色')
 url=cfg['ttsURL']
 p=urlsplit(url)
 if (not p.hostname or p.username is not None or p.query or p.fragment or '\\' in url or any(ch.isspace() for ch in url)
     or not (aliyun(url) or wire.volc(url,wire.TTS) or p.scheme=='https' or (p.scheme=='http' and p.hostname=='127.0.0.1'))):
  raise ValueError('合成需要 HTTPS 或百炼、火山 WSS 地址')
 token=data.get('ttsToken','').strip()
 if token and not token.isprintable():raise ValueError('合成密钥无效')
 if old.get('ttsURL')!=url:
  if save:c.execute('delete from tts_endpoint')
 elif not token:
  token=tts_private(c,cfg.copy()).get('_ttsToken','')
 if not token and (aliyun(url) or wire.volc(url,wire.TTS) or p.hostname=='api.openai.com'):raise ValueError('请填写语音合成密钥')
 if not save:cfg['_ttsToken']=token
 elif token:
  c.execute('insert or replace into tts_endpoint values(1,?)',(win32crypt.CryptProtectData(token.encode(),'EchoDesk TTS',None,None,None,1),))

def tts_private(c,cfg):
 row=c.execute('select token from tts_endpoint where id=1').fetchone()
 cfg['_ttsToken']=win32crypt.CryptUnprotectData(row[0],None,None,None,1)[1].decode() if row else ''
 return cfg

def synth(text,cfg):
 if not cfg.get('cloudTTS') or not 0<len(text.strip())<=100:raise ValueError('请检查合成设置和文本长度')
 token=cfg.get('_ttsToken','')
 if aliyun(cfg['ttsURL']) or wire.volc(cfg['ttsURL'],wire.TTS):
  try:return wire.pcm_wav(b''.join(stream_tts(text,cfg)))
  except Exception as e:raise ValueError('云端合成失败，请确认音色、密钥和资源') from e
 try:
  with requests.post(cfg['ttsURL'],json=dict(model=cfg['ttsModel'],voice=cfg['ttsVoice'],input=text,response_format='wav'),
        headers={'Authorization':'Bearer '+token} if token else {},stream=True,allow_redirects=False,timeout=(5,22)) as r:
   if r.status_code!=200:raise ValueError('语音合成 HTTP '+str(r.status_code))
   buf=bytearray()
   for block in r.iter_content(65536):
    buf.extend(block)
    if len(buf)>6000000:raise ValueError('合成音频过大')
  with sf.SoundFile(io.BytesIO(buf)) as f:
   if f.format not in ('WAV','WAVEX') or f.channels!=1 or not 8000<=f.samplerate<=48000 or not 0<len(f)<=30*f.samplerate:
    raise ValueError('请使用不超过 30 秒的单声道 WAV 合成接口')
   if len(f.read(dtype='float32'))!=len(f):raise ValueError('合成音频不完整')
  return bytes(buf)
 except (requests.RequestException,RuntimeError,OSError) as exc:
  raise ValueError('合成请求失败或返回的 WAV 无效') from exc

def stream_tts(text,cfg):
 # Reopen a broken session once, only while no audio has been yielded.
 for attempt in range(2):
  played=False
  try:
   for packet in wire.speak_chunks(text,cfg):
    played=True
    yield packet
   return
  except Exception as exc:
   if played or attempt or isinstance(exc,ValueError):
    raise ValueError('流式合成中断，请检查语音资源与网络') from exc

def windows_voice(text):
 import tempfile,pythoncom,win32com.client
 from pathlib import Path
 pythoncom.CoInitialize()
 try:
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'reply.wav'
   voice=win32com.client.Dispatch('SAPI.SpVoice')
   output=win32com.client.Dispatch('SAPI.SpFileStream')
   output.Format.Type=22
   output.Open(str(path),3,False)
   try:
    voice.AudioOutputStream=output
    voice.Speak(text,16)
   finally:output.Close()
   return path.read_bytes()
 except Exception as exc:raise ValueError('云端和 Windows 本地合成都不可用') from exc
 finally:pythoncom.CoUninitialize()
