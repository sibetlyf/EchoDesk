"""Optional multipart transcription. Never send local dictation, enrollment samples or draft hypotheses."""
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
  cfg.update(audioURL='',audioModel='',audioConsent=False)
  return
 url=cfg['audioURL'].strip()
 endpoint=urlsplit(url)
 if (not endpoint.hostname or endpoint.username or endpoint.password or endpoint.fragment or endpoint.query
    or '\\' in url or any(char.isspace() for char in url)
    or not aliyun(url) and endpoint.scheme!='https' and not(endpoint.scheme=='http' and endpoint.hostname=='127.0.0.1')):
  raise ValueError('语音转写需要 HTTPS 或百炼北京 WSS 完整地址')
 if not cfg['audioModel'].strip() or not data.get('audioConsent') is True:
  raise ValueError('请填写转写模型并单独授权发送会议语音')
 cfg.update(audioURL=url,audioConsent=True)
 value=data.get('audioToken','').strip()
 if aliyun(url) and not value and (old.get('audioURL')!=url or not c.execute('select 1 from audio_endpoint').fetchone()):
  raise ValueError('请填写百炼北京语音密钥')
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
 if aliyun(cfg['audioURL']):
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
 for line in cfg['dictionary'].splitlines():
  wrong,sep,right=line.partition('=')
  if sep and wrong.strip() and right.strip():text=text.replace(wrong.strip(),right.strip())
 return text

def dashscope(samples,cfg,*,text=None):
 import websocket,json,uuid,time
 task=str(uuid.uuid4())
 def frame(action,**fields):
  return json.dumps(dict(header=dict(action=action,task_id=task,streaming='duplex'),payload=dict(**{'input':{},**fields})))
 sock=None
 try:
  token=cfg['_audioToken']
  if not token or not token.isprintable():raise ValueError('语音密钥无效')
  sock=websocket.create_connection(cfg['audioURL'],timeout=6,redirect_limit=0,
       header=['Authorization: Bearer '+token])
  audio=bytearray()
  if text is None:
   sock.send(frame('run-task',task_group='audio',task='asr',function='recognition',
       model=cfg['audioModel'],parameters=dict(format='pcm',sample_rate=16000)))
  else:
   sock.send(frame('run-task',task_group='audio',task='tts',function='SpeechSynthesizer',
       model=cfg['ttsModel'],parameters=dict(text_type='PlainText',voice=cfg['ttsVoice'],format='pcm',sample_rate=24000)))
  started=False
  sentences={}
  deadline=time.monotonic()+24
  for _ in range(1024):
   left=deadline-time.monotonic()
   if left<=0:break
   sock.settimeout(min(left,8))
   packet=sock.recv()
   if text is not None and started and isinstance(packet,bytes):
    audio.extend(packet)
    if len(audio)>1440000:raise ValueError('合成超过 30 秒')
    continue
   msg=json.loads(packet)
   head=msg['header']
   if head['task_id']!=task:raise ValueError('语音任务标识不匹配')
   event=head['event']
   if event=='task-started' and not started:
    started=True
    if text is not None:
     sock.send(frame('continue-task',input=dict(text=text)))
     sock.send(frame('finish-task'))
     continue
    pcm=io.BytesIO()
    sf.write(pcm,samples,16000,format='RAW',subtype='PCM_16',endian='LITTLE')
    pcm.seek(0)
    while block:=pcm.read(3200):sock.send_binary(block)
    sock.send(frame('finish-task'))
   elif event=='result-generated' and started:
    if text is not None:continue
    s=msg['payload']['output']['sentence']
    if not s.get('heartbeat') and (s.get('sentence_end') or s.get('end_time') is not None):
     sentences[int(s['begin_time'])]=s['text']
   elif event=='task-finished' and started:
    if text is not None:
     import wave
     if not audio or len(audio)%2:raise ValueError('合成音频为空或不完整')
     out=io.BytesIO()
     with wave.open(out,'wb') as stream:
      stream.setparams((1,2,24000,0,'NONE',''))
      stream.writeframes(audio)
     return out.getvalue()
    return ''.join(sentences[t] for t in sorted(sentences)).strip()
   else:raise ValueError('百炼语音任务未成功，请检查地域、密钥与模型')
  raise ValueError('语音服务等待超时')
 except (websocket.WebSocketException,OSError,KeyError,TypeError,json.JSONDecodeError) as exc:
  raise ValueError('百炼 WSS 连接或响应异常') from exc
 finally:
  if sock:sock.close(timeout=1)

def configure_tts(c,cfg,old,data,save):
 if not cfg.get('cloudTTS'):
  if save:c.execute('delete from tts_endpoint')
  cfg.update(ttsURL='',ttsVoice='',ttsModel='')
  return
 for key in ('ttsURL','ttsModel','ttsVoice'):
  cfg[key]=cfg[key].strip()
  if not cfg[key]:raise ValueError('请填写语音合成地址、模型及音色')
 url=cfg['ttsURL']
 p=urlsplit(url)
 if (not p.hostname or p.username is not None or p.query or p.fragment or '\\' in url or any(ch.isspace() for ch in url)
     or not (aliyun(url) or p.scheme=='https' or (p.scheme=='http' and p.hostname=='127.0.0.1'))):
  raise ValueError('合成需要 HTTPS 或百炼北京 WSS 地址')
 token=data.get('ttsToken','').strip()
 if token and not token.isprintable():raise ValueError('合成密钥无效')
 if old.get('ttsURL')!=url:
  if save:c.execute('delete from tts_endpoint')
 elif not token:
  token=tts_private(c,cfg.copy()).get('_ttsToken','')
 if not token and (aliyun(url) or p.hostname=='api.openai.com'):raise ValueError('请填写语音合成密钥')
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
 if aliyun(cfg['ttsURL']):
  return dashscope(None,dict(cfg,audioURL=cfg['ttsURL'],_audioToken=token),text=text)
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
