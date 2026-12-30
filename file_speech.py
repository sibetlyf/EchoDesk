"""Offline second pass over every sample. No public buckets or external URL shorteners."""
import base64,io,time,uuid
from urllib.parse import urlsplit
import requests,soundfile as sf
import numpy as np
import speech_wire as wire

def request(method,url,**kwargs):
    # Only GETs are safe to retry. A submitted job may already be billable.
    for attempt in range(3):
        try:
            r=requests.request(method,url,timeout=(6,120),allow_redirects=False,**kwargs)
            if method!='GET' or r.status_code not in (429,502,503,504) or attempt==2:
                break
            r.close()
        except (requests.Timeout,requests.ConnectionError):
            if method!='GET' or attempt==2:
                raise
        time.sleep(1<<attempt)
    if r.status_code!=200:raise ValueError('录音复核 HTTP '+str(r.status_code))
    return r

def oss(url):
    p=urlsplit(url)
    if p.scheme!='https' or not (p.hostname or '').endswith('.aliyuncs.com') or p.username is not None or p.port not in (None,443):
        raise ValueError('无效的百炼临时存储地址')
    return url

def ali(wav,cfg,check):
    host=urlsplit(cfg['audioURL']).hostname
    api='https://'+host+'/api/v1/'
    headers={'Authorization':'Bearer '+cfg['_audioToken']}
    model=cfg.get('fileModel') or 'paraformer-v2'
    p=request('GET','https://dashscope.aliyuncs.com/api/v1/uploads',headers=headers,params={'action':'getPolicy','model':model}).json()['data']
    name=uuid.uuid4().hex+'.wav'
    key=p['upload_dir']+'/'+name
    fields={'OSSAccessKeyId':p['oss_access_key_id'],'Signature':p['signature'],'policy':p['policy'],
            'x-oss-object-acl':p['x_oss_object_acl'],'x-oss-forbid-overwrite':p['x_oss_forbid_overwrite'],
            'key':key,'success_action_status':'200'}
    check()
    request('POST',oss(p['upload_host']),data=fields,files={'file':(name,wav,'audio/wav')})
    check()
    task=request('POST',api+'services/audio/asr/transcription',
        headers={**headers,'X-DashScope-Async':'enable','X-DashScope-OssResourceResolve':'enable'},
        json=dict(model=model,input=dict(file_urls=['oss://'+key]),parameters=dict(channel_id=[0],diarization_enabled=True))).json()['output']['task_id']
    deadline=time.monotonic()+1800
    wait=1
    while time.monotonic()<deadline:
        time.sleep(wait)
        check()
        wait=min(8,wait+1)
        result=request('GET',api+'tasks/'+task,headers=headers).json()['output']
        if result['task_status'] in ('PENDING','RUNNING'):continue
        if result['task_status']!='SUCCEEDED':raise ValueError('百炼录音转写任务未成功')
        data=request('GET',oss(result['results'][0]['transcription_url'])).json()
        return data['transcripts'][0]['sentences']
    raise ValueError('百炼录音复核超时')

def volc(wav,cfg,check):
    if '/plan/' in cfg['audioURL']:raise ValueError('火山订阅地址不支持录音极速版，请配置本地复核')
    headers={'X-Api-Resource-Id':'volc.bigasr.auc_turbo','X-Api-Request-Id':wire.ident(),'X-Api-Sequence':'-1'}
    if cfg.get('audioAppId'):
        headers.update({'X-Api-App-Key':cfg['audioAppId'],'X-Api-Access-Key':cfg['_audioToken']})
    else:headers['X-Api-Key']=cfg['_audioToken']
    check()
    result=request('POST','https://openspeech.bytedance.com/api/v3/auc/bigmodel/recognize/flash',headers=headers,
        json=dict(user=dict(uid='echodesk'),audio=dict(data=base64.b64encode(wav).decode('ascii')),
        request=dict(model_name='bigmodel',show_utterances=True,enable_speaker_info=True,enable_itn=True,enable_punc=True)))
    if result.headers.get('X-Api-Status-Code')!='20000000':raise ValueError('火山极速录音识别失败，请检查资源权限')
    return [dict(begin_time=u['start_time'],end_time=u['end_time'],text=u['text'],
        speaker_id=u.get('speaker_id',u.get('additions',{}).get('speaker'))) for u in result.json()['result']['utterances']]

MAX_FRAMES = 16000*60*20

def blocks(f):
    # Split in a low-energy 200 ms window near the boundary. Re-read the
    # remaining tail so every PCM sample belongs to exactly one job.
    while f.tell()<len(f):
        base=f.tell()
        block=f.read(MAX_FRAMES,dtype='int16')
        if f.tell()<len(f):
            width=3200
            count=min(40,len(block)//width//2)
            if count:
                tail=block[-width*count:].astype(np.float32).reshape(count,width)
                energy=np.mean(tail*tail,axis=1)
                index=count-1-int(np.argmin(energy[::-1]))
                cut=len(block)-width*(count-index)+width//2
                if energy[index] < max(128**2,0.15*np.median(energy)):
                    block=block[:cut]
                    f.seek(base+cut)
        yield base,block


def full(path,cfg,check=lambda:None):
    if not (cfg.get('cloudReview') and cfg.get('cloudAudio') and cfg.get('audioConsent')):
        raise ValueError('未开启云端录音复核')
    send=ali if wire.ali(cfg['audioURL']) else volc if wire.volc(cfg['audioURL']) else None
    if not send:raise ValueError('此接口不支持云端录音复核')
    rows=[]
    with sf.SoundFile(path) as f:
        if f.channels!=1 or f.samplerate!=16000:raise ValueError('复核音轨格式不符')
        # Bound request memory. Full coverage, no voice-activity trimming.
        for job,(base,block) in enumerate(blocks(f)):
            check()
            wav=io.BytesIO()
            sf.write(wav,block,16000,format='WAV',subtype='PCM_16')
            for item in send(wav.getvalue(),cfg,check):
                row=dict(item)
                for k in ('begin_time','end_time'):row[k]=int(row[k])+base//16
                if row.get('speaker_id') is not None and len(f)>MAX_FRAMES:
                    # File speaker IDs are scoped to one job, not identities.
                    label=str(row['speaker_id'])
                    if not label.isdigit() or int(label)>999:raise ValueError('说话人编号无效')
                    row['speaker_id']=job*1000+int(label)
                rows.append(row)
    return {'transcripts':[{'sentences':rows}]}
