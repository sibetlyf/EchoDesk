"""Synthetic Windows speech only. No microphone or audio device writes."""
from pathlib import Path
import os,sys,time,tempfile,io
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import win32com.client as com
import personal_voice as voice
import soundfile as sf
from contextlib import contextmanager
import sqlite3
@contextmanager
def db():
    with conn:yield conn
conn=sqlite3.connect(':memory:')
with tempfile.TemporaryDirectory() as tmp:
    s=com.Dispatch("SAPI.SpVoice")
    s.Voice=next(t for t in s.GetVoices() if "Huihui" in t.GetDescription())
    out=com.Dispatch("SAPI.SpFileStream")
    path=Path(tmp)/"sample.wav"
    out.Format.Type=22
    out.Open(str(path),3,False)
    s.AudioOutputStream=out
    s.Speak(voice.script)
    out.Close()
    raw=path.read_bytes()
    print(sf.info(path),voice.routes(),flush=True)
    voice.schema(conn)
    voice.enroll(conn,raw,'own-local')
    assert conn.execute('select ref from personal').fetchone()[0][:4]!=b'RIFF'
    import speech
    for i in range(4):
        start=time.perf_counter()
        wav=voice.synth(db,"这是智能助手，会议决定周五发布新版本。")
        elapsed=time.perf_counter()-start
        x,sr=sf.read(io.BytesIO(wav),dtype='float32')
        print('seconds',elapsed,'duration',len(x)/sr,flush=True)
        print(speech.transcribe(voice.resample_poly(x,16000,sr),'zh',''),flush=True)
    conn.execute('delete from personal')
    try:voice.synth(db,'你好')
    except ValueError:pass
    else:raise AssertionError('revoked')
    if '--fixture' in sys.argv:Path('.scratch/artificial.wav').write_bytes(raw)
