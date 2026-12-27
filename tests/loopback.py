"""Realtek digital endpoint only, default excluded without an explicit test flag; no microphone. Test actual process detection and restart."""
import sys, subprocess, requests, tempfile, time, os, re
from pathlib import Path
import pyaudiowpatch as pa, numpy as np, soundfile as sf
from scipy.signal import resample_poly
root=Path(__file__).resolve().parents[1]
exe=Path(sys.argv[1]).resolve()
fixture=root/'test-output/EchoDeskFlowFixture.exe'
url='http://127.0.0.1:19866'
def wait(fn,seconds=14):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  out=fn()
  if out:return out
  time.sleep(.22)
 raise TimeoutError(fn)
with tempfile.TemporaryDirectory() as tmp,pa.PyAudio() as audio:
 api=audio.get_host_api_info_by_type(pa.paWASAPI)
 devices=[d for d in audio.get_device_info_generator() if d['hostApi']==api['index']]
 allow_digital='--idle-digital' in sys.argv
 out=next(d for d in devices if (d['index']!=api['defaultOutputDevice'] or allow_digital) and d['name'].startswith('Realtek Digital Output') and d['maxOutputChannels']>=2)
 loop=next(d for d in devices if d['isLoopbackDevice'] and out['name'] in d['name'])
 rate=int(out['defaultSampleRate'])
 assert api['defaultOutputDevice']!=out['index'] or allow_digital
 sample,sr=sf.read(root.parent/'meeting-ref/openasr/fixtures/zh_sample.wav',dtype='float32')
 if sample.ndim==2:sample=sample.mean(axis=1)
 src=resample_poly(sample,rate,sr)*(.065 if allow_digital else .42)
 app=subprocess.Popen([str(exe),'--headless'],env=dict(os.environ,ECHO_MODEL_DIR=str(Path(__file__).resolve().parents[1]/"models"),MEETING_PORT='19866',MEETING_DATA=tmp),creationflags=subprocess.CREATE_NO_WINDOW)
 client=None
 def launch():
  global client
  client=subprocess.Popen([str(fixture),'live'],creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL)
 def leave():
  if client and client.poll()==None:client.terminate();client.wait(timeout=4)
 try:
  def start():
   try:return requests.get(url,timeout=1).text
   except requests.RequestException:return None
  token=re.search('name="session" content="([^"]+)"',wait(start))[1]
  def api_call(path,body=None):
   r=requests.request('POST' if body is not None else 'GET',url+'/api/'+path,json=body,headers={'X-Session':token},timeout=10)
   assert r.ok,r.text[:150]
   return r.json()
  stream=audio.open(format=pa.paFloat32,rate=rate,channels=2,output=True,output_device_index=out['index'])
  def play(buf):
   stream.write(np.repeat(buf.astype('float32'),2).tobytes())
  def quiet():
   test=audio.open(format=pa.paFloat32,rate=int(loop['defaultSampleRate']),channels=min(2,loop['maxInputChannels']),input=True,input_device_index=loop['index'],frames_per_buffer=rate//10)
   try:
    for _ in range(10):
     play(np.zeros(rate//10))
     samples=np.frombuffer(test.read(rate//10,exception_on_overflow=False),dtype='float32')
     assert np.max(np.abs(samples))<1e-5,'Endpoint busy; test cancelled'
   finally:test.close()
  quiet()
  print('Realtek digital endpoint silent',flush=True)
  launch()
  k=wait(lambda:next((r['key'] for r in api_call('running') if r['name']==fixture.name.lower() and Path(r['path'])==fixture),None))
  api_call('watch',dict(grace=15))
  began=time.monotonic()
  api_call('watch',dict(key=k,mode='auto',consent=True,system=loop['index']))
  mid=wait(lambda:api_call('pulse')['mid'])
  print('auto started',round(time.monotonic()-began,3),'seconds',flush=True)
  play(np.zeros(rate//3));play(src[:rate*8]);play(np.zeros(rate))
  leave()
  wait(lambda:api_call('pulse')['waiting'])
  print('process exited, paused',flush=True)
  launch()
  wait(lambda:not api_call('pulse')['waiting'])
  assert mid==api_call('pulse')['mid']
  print('process returned, resumed same meeting',flush=True)
  play(np.zeros(rate//3));play(src[rate*8:]);play(np.zeros(rate))
  leave()
  wait(lambda:not api_call('pulse')['mid'],32)
  def complete():
   data=api_call('state?id='+mid)
   return data if data['reports'] and data['reports'][0]['phase']=='已整理' else None
  data=wait(complete,55)
  text=''.join(l['text'] for l in data['lines'])
  events=[r['kind'] for r in api_call('watch')['events'] if r['mid']==mid][::-1]
  print('lines',len(data['lines']),'events',events,'meetings',len(data['meetings']),'reports',len(data['reports']),'notes',len(data['notes']),flush=True)
  assert len(data['meetings'])==1 and events==['start','suspend','resume','suspend','finish']
  assert '公园' in text and ('电影' in text or '读书' in text)
  assert data['notes']
  info=api_call('review/'+mid)['revision']
  import json
  assert info and info['progress']==100 and json.loads(info['proposal']),info and info['detail']
  print('second pass',info['phase'],len(json.loads(info['original'])),len(json.loads(info['proposal'])),flush=True)
  print('WASAPI PASS',flush=True)
 finally:
  leave()
  if 'stream' in locals():stream.close()
  app.terminate();app.wait(timeout=7)
