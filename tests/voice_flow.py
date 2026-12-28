"""Local synthesis -> local ASR -> one-shot assistant -> memory sink. No real audio output."""
import tempfile,sys,os,time,threading,queue,io
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import win32com.client as com
import soundfile as sf
import numpy as np
with tempfile.TemporaryDirectory() as folder:
 os.environ['MEETING_DATA']=folder
 import app,personal_voice as voice,copilot,speech
 app.init()
 def render(text):
    path=Path(folder)/'temporary.wav'
    synthesizer=com.Dispatch('SAPI.SpVoice')
    synthesizer.Voice=next(t for t in synthesizer.GetVoices() if 'Huihui' in t.GetDescription())
    out=com.Dispatch("SAPI.SpFileStream");out.Format.Type=22;out.Open(str(path),3,False)
    synthesizer.AudioOutputStream=out;synthesizer.Speak(text);out.Close()
    return path.read_bytes()
 with app.db() as c:
    c.execute("insert into meetings(id,title,status) values('m','隔离测试','录制中')")
    voice.enroll(c,render(voice.script),'own-local')
 probe=render('今天的演示会议将检查几个产品进度，下面开始确认。')
 ref,ref_rate=sf.read(io.BytesIO(probe),dtype='float32')
 vector=speech.voiceprint(speech.mono(ref.reshape(-1,1),ref_rate))
 with app.db() as c:
    c.execute('insert into voices(name,space,vector) values(?,?,?)',('测试合成提问人',app.SPACE,app.seal_voice(vector.tobytes())))
 q='新版本什么时候发布'
 name='小林'
 question=render(name+'，'+q+'？')
 audio,rate=sf.read(io.BytesIO(question),dtype='float32')
 samples=speech.mono(audio.reshape(-1,1),rate)
 cap=SimpleNamespace(mid='m',selected={'system':1},paused=threading.Event(),stop=threading.Event(),network_hold=False,
       recovering={},levels={},partial={},work=queue.Queue(),frames={'system':len(samples)})
 app.current=cap
 score=float(speech.embedding(samples)@vector)
 print('independent reference score',round(score,3),'duration',round(len(samples)/16000,2),flush=True)
 incoming=speech.transcribe(samples)
 print('heard',incoming,flush=True)
 assert copilot.norm(incoming)==name+q
 received=[];times=[]
 def sink(wav,route,valid):
    assert route=='isolated' and valid()
    received.append(wav);times.append(time.monotonic())
 response='会议决定周五发布新版本。'
 with patch.object(voice,'routes',return_value=[dict(id='isolated')]),patch.object(voice,'output',side_effect=sink):
    for i in range(2):
        token,clip=app.live.sample(response)
        xs,sr=sf.read(io.BytesIO(clip),dtype='float32')
        print('recheck',speech.transcribe(speech.mono(xs.reshape(-1,1),sr),'zh',''),flush=True)
        try:
            if not token:raise ValueError('无合格样本，保留草稿')
            app.live.arm(dict(mid='m',alias=name,question=q,answer=response,route='isolated',consent=True,preview=token,asker='测试合成提问人'))
            break
        except ValueError as exc:
            print('guard blocked synthesis',i+1,str(exc),flush=True)
    else:raise AssertionError('no matching replay')
    start=time.monotonic()
    app.decode('m','system',0,samples,speech.SpeakerBank(),dict(diarize=False,language='auto',asr='sensevoice',dictionary=''))
    app.live.q.join()
    for _ in range(100):
        time.sleep(.06)
        if app.live.info() is None:break
    with app.db() as c:state=c.execute('select phase,answer from live_jobs').fetchone()
    print('result',tuple(state),flush=True)
    assert received==[clip] and state['phase']=='已输出'
    print('one-shot memory sink',round(times[0]-start,2),'seconds including 3s veto; attempts',i+1,flush=True)
 app.current=None
 print('VOICE FLOW PASS')
