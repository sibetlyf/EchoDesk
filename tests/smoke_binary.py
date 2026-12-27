from pathlib import Path
import os,subprocess,sys,time,tempfile,re,requests
base=Path(__file__).resolve().parent.parent
bin=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else base/'dist/EchoDesk/EchoDesk.exe'
with tempfile.TemporaryDirectory() as t:
 proc=subprocess.Popen([str(bin),'--headless'],cwd=bin.parent,env=dict(os.environ,ECHO_MODEL_DIR=str(Path(__file__).resolve().parents[1]/"models"),MEETING_PORT='19798',MEETING_DATA=t),creationflags=subprocess.CREATE_NO_WINDOW)
 try:
  url='http://127.0.0.1:19798'
  for i in range(80):
   try:
    if requests.get(url+'/api/health',timeout=1).status_code==403:break
   except requests.RequestException:pass
   if proc.poll()!=None:break
   time.sleep(.25)
  else:raise RuntimeError('startup timeout')
  if proc.poll()!=None:raise RuntimeError('launch exit '+str(proc.returncode))
  headers={'X-Session':re.search('name="session" content="([^"]+)"',requests.get(url).text)[1]}
  def get(path,payload=None):
   r=requests.request('GET' if payload is None else 'POST',url+'/api/'+path,json=payload,headers=headers,timeout=30)
   assert r.ok,r.text[:200]
   return r.json()
  print('health',get('health'),flush=True)
  print(len(get('running')),'running apps /',len(get('watch')['apps']),'rules')
  assert requests.get(url+'/api/state').status_code==403
  wav=base.parent/'meeting-ref/openasr/fixtures/zh_sample.wav'
  with wav.open('rb') as f:
   r=requests.post(url+'/api/meeting',headers=headers,data={'title':'语音检验','mode':'file'},files={'file':('sample.wav',f)})
   assert r.ok,r.text[:500]
  mid=r.json()['id']
  for i in range(120):
   s=get('state?id='+mid)
   if s['meetings'][0]['status']!='转写中':break
   time.sleep(.3)
  print('ASR',len(s['lines']),s['meetings'][0]['status'],s['meetings'][0]['error'],flush=True)
  assert '公园' in ''.join(x['text'] for x in s['lines'])
  for _ in range(100):
   s=get('state?id='+mid)
   if s['reports'] and s['reports'][0]['phase']!='整理中':break
   time.sleep(.4)
  print('agent',s['reports'][0]['phase'],s['reports'][0]['body'][:100])
  assert s['reports'][0]['phase']=='已整理'
  print('PASS',flush=True)
 finally:
  proc.terminate();proc.wait(timeout=7)
  if (Path(t)/'app.log').exists():print((Path(t)/'app.log').read_text('utf8')[-640:])

