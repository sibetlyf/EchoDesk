"""Optional multipart transcription. Never send local dictation, enrollment samples or draft hypotheses."""
import io,requests,soundfile as sf,win32crypt
from urllib.parse import urlsplit
def setup(c):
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
    or endpoint.scheme!='https' and not(endpoint.scheme=='http' and endpoint.hostname=='127.0.0.1')):
  raise ValueError('语音转写需要有效的 HTTPS 接口完整地址')
 if not cfg['audioModel'].strip() or not data.get('audioConsent') is True:
  raise ValueError('请填写转写模型并单独授权发送会议语音')
 cfg.update(audioURL=url,audioConsent=True)
 value=data.get('audioToken','').strip()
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
 for line in cfg['dictionary'].splitlines():
  wrong,sep,right=line.partition('=')
  if sep and wrong.strip() and right.strip():text=text.replace(wrong.strip(),right.strip())
 return text
