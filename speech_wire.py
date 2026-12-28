"""Provider wire formats. No credentials, speech or signed URLs are logged."""
import gzip, io, json, re, struct, time, uuid, wave
import websocket

HOST='wss://openspeech.bytedance.com/api/v3/'
ASR='sauc/bigmodel_async'
TTS='tts/bidirection'
def volc(url,kind=ASR):
    return url in (HOST+kind,HOST+'plan/'+kind)

def ali(url):
    return bool(re.fullmatch(r'wss://(?:dashscope\.aliyuncs\.com|[a-z0-9-]+\.cn-beijing\.maas\.aliyuncs\.com)/api-ws/v1/inference',url))

def ident():
    return str(uuid.uuid4())

def connect(cfg,tts=False):
    prefix='tts' if tts else 'audio'
    url=cfg[prefix+'URL']
    token=cfg.get('_'+prefix+'Token','')
    if not token or not token.isprintable():raise ValueError('请检查语音密钥')
    if ali(url):
        headers=['Authorization: Bearer '+token]
    elif volc(url,TTS if tts else ASR):
        resource=cfg[prefix+'Model']
        if not re.fullmatch('[a-zA-Z0-9_.-]{1,100}',resource):raise ValueError('火山资源 ID 无效')
        headers=['X-Api-Connect-Id: '+ident(),'X-Api-Request-Id: '+ident(),'X-Api-Resource-Id: '+resource]
        app=cfg.get(prefix+'AppId','').strip()
        if app:
            if not re.fullmatch('[a-zA-Z0-9_-]{1,80}',app) or '/plan/' in url:raise ValueError('请检查火山 App ID 或改用单密钥')
            headers+=['X-Api-App-Key: '+app,'X-Api-Access-Key: '+token]
        else:headers.append('X-Api-Key: '+token)
    else:raise ValueError('未知语音接口')
    return websocket.create_connection(url,timeout=6,redirect_limit=0,header=headers)

def u32(n):return struct.pack('>I',n)
def field(data):return u32(len(data))+data
def encode(data):return json.dumps(data,ensure_ascii=False).encode()

def sauc(sequence,data,final=False):
    init=isinstance(data,dict)
    flags=3 if final else 1
    return bytes([0x11,(0x10 if init else 0x20)|flags,0x11 if init else 1,0])+struct.pack('>i',-sequence if final else sequence)+field(gzip.compress(encode(data) if init else data))

def tts_event(code,sid='',payload=None):
    return bytes([0x11,0x14,0x10,0])+u32(code)+(field(sid.encode()) if sid else b'')+field(encode(payload or {}))

def unpack(packet,session=''):
    if not isinstance(packet,bytes) or len(packet)<8 or packet[0]>>4!=1:raise ValueError('火山语音响应不完整')
    pos=(packet[0]&15)*4
    kind=packet[1]>>4
    flags=packet[1]&15
    def number():
        nonlocal pos
        val=struct.unpack_from('>I',packet,pos)[0]
        pos+=4
        return val
    def take():
        nonlocal pos
        n=number()
        if n>len(packet)-pos:raise ValueError('语音包长度不符')
        pos+=n
        return packet[pos-n:pos]
    if kind==15:raise ValueError('火山语音请求失败，请检查资源权限和密钥')
    if flags&1:number()
    event=number() if flags&4 else 0
    if event:
        ref=take()
        if event>=100 and session and ref!=session.encode():raise ValueError('火山会话标识不符')
    payload=take()
    if (packet[2]&15)==1:payload=gzip.decompress(payload)
    if kind!=11 and payload:payload=json.loads(payload)
    return event,bool(flags&2),payload

def ali_frame(action,task_id,**fields):
    return json.dumps(dict(header=dict(action=action,task_id=task_id,streaming='duplex'),payload={'input':{},**fields}))

class Recognition:
    def __init__(self,cfg):
        self.ali=ali(cfg['audioURL'])
        self.id=ident()
        self.sequence=1
        self.sock=connect(cfg)
        try:
            if self.ali:
                self.sock.send(ali_frame('run-task',self.id,task_group='audio',task='asr',function='recognition',
                    model=cfg['audioModel'],parameters=dict(format='pcm',sample_rate=16000,heartbeat=True)))
                if self.message()['header']['event']!='task-started':raise ValueError('百炼转写未启动')
            else:
                self.sock.send_binary(sauc(1,dict(user=dict(uid='echodesk'),audio=dict(format='pcm',codec='raw',
                    rate=16000,bits=16,channel=1),request=dict(model_name='bigmodel',enable_itn=True,
                    enable_punc=True,show_utterances=True,result_type='full',enable_nonstream=True))))
            self.sock.settimeout(15)
        except Exception:
            self.close()
            raise

    def message(self):
        msg=json.loads(self.sock.recv())
        if msg['header']['task_id']!=self.id:raise ValueError('百炼任务不匹配')
        return msg

    def send(self,pcm):
        if self.ali:self.sock.send_binary(pcm)
        else:
            self.sequence+=1
            self.sock.send_binary(sauc(self.sequence,pcm))

    def finish(self):
        if self.ali:self.sock.send(ali_frame('finish-task',self.id))
        else:self.sock.send_binary(sauc(self.sequence+1,b'',True))

    def read(self):
        """Return final flag and (start ms, end ms, text, definite) tuples."""
        if self.ali:
            msg=self.message()
            event=msg['header']['event']
            if event=='task-finished':return True,[]
            if event!='result-generated':raise ValueError('百炼转写失败')
            s=msg['payload']['output']['sentence']
            if s.get('heartbeat'):return False,[]
            return False,[(s['begin_time'],s.get('end_time'),s.get('text',''),bool(s.get('sentence_end',s.get('end_time') is not None)))]
        _,done,msg=unpack(self.sock.recv())
        r=msg.get('result') or {}
        if isinstance(r,list):r=r[0] if r else {}
        parts=[(u['start_time'],u.get('end_time'),u.get('text',''),u.get('definite',False) or done)
               for u in r.get('utterances',[])]
        if not parts and r.get('text'):parts=[(0,msg.get('audio_info',{}).get('duration'),r['text'],done)]
        return done,parts

    def close(self):
        try:self.sock.close(timeout=.4)
        except Exception:pass

def speak_chunks(text,cfg):
    """Return 24 kHz mono PCM progressively. A failed partial reply is never replayed."""
    sock=connect(cfg,True)
    task=ident()
    started=False
    total=0
    deadline=time.monotonic()+32
    try:
        model,voice=cfg['ttsModel'],cfg['ttsVoice']
        is_ali=ali(cfg['ttsURL'])
        if is_ali:
            sock.send(ali_frame('run-task',task,task_group='audio',task='tts',function='SpeechSynthesizer',
                model=model,parameters=dict(text_type='PlainText',voice=voice,format='pcm',sample_rate=24000)))
        else:
            req=dict(user=dict(uid='echodesk'),namespace='BidirectionalTTS',
                     req_params=dict(speaker=voice,audio_params=dict(format='pcm',sample_rate=24000)))
            sock.send_binary(tts_event(1))
        while time.monotonic()<deadline:
            packet=sock.recv()
            if is_ali:
                if not isinstance(packet,bytes):
                    msg=json.loads(packet)['header']
                    if msg['task_id']!=task:raise ValueError('合成任务不匹配')
                    event=msg['event']
                    if event=='task-started' and not started:
                        started=True
                        for phrase in re.findall(r'[^。！？]+[。！？]*|[。！？]+',text):
                            sock.send(ali_frame('continue-task',task,input=dict(text=phrase)))
                        sock.send(ali_frame('finish-task',task))
                    elif event=='task-finished' and started:break
                    elif event!='result-generated':raise ValueError('百炼语音合成失败')
                    continue
            else:
                code,_,packet=unpack(packet,task)
                if code==50:sock.send_binary(tts_event(100,task,dict(req,event=100)))
                elif code==150 and not started:
                    started=True
                    for phrase in re.findall(r'[^。！？]+[。！？]*|[。！？]+',text):
                        sock.send_binary(tts_event(200,task,dict(req,event=200,req_params=dict(req['req_params'],text=phrase))))
                    sock.send_binary(tts_event(102,task))
                elif code==152 and started:
                    sock.send_binary(tts_event(2))
                    break
                elif code in (51,52,153,151):raise ValueError('火山合成会话失败')
                if code!=352:continue
            if not started or not isinstance(packet,bytes):raise ValueError('合成顺序异常')
            total+=len(packet)
            if total>1440000:raise ValueError('合成超过 30 秒')
            if packet:yield packet
        else:raise ValueError('合成超时')
        if not total or total%2:raise ValueError('合成音频为空或不完整')
    finally:
        try:sock.close(timeout=.4)
        except Exception:pass

def pcm_wav(audio):
    out=io.BytesIO()
    with wave.open(out,'wb') as w:
        w.setparams((1,2,24000,0,'NONE',''))
        w.writeframes(audio)
    return out.getvalue()
