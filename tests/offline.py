"""Exercise just the CPU runtime from the extracted package on a disposable loopback port."""
import requests,time,sys,subprocess,os,socket
from pathlib import Path
d=Path(sys.argv[1]).resolve()/'_internal'
with socket.socket() as sock:
 sock.bind(('127.0.0.1',0))
 address='127.0.0.1:'+str(sock.getsockname()[1])
url='http://'+address+'/api/'
env=dict(os.environ,OLLAMA_HOST=address,OLLAMA_MODELS=str(Path(__file__).resolve().parents[1]/'models/ollama'),OLLAMA_NO_CLOUD='1',OLLAMA_KEEP_ALIVE='0')
p=subprocess.Popen([str(d/'runtime/ollama.exe'),'serve'],cwd=d/'runtime',env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=open('tests/cpu.log','wb'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import owned
owned.bind(p)
try:
 for i in range(100):
  if p.poll()!=None:raise RuntimeError('failed to start bundled model runtime')
  try:
   if requests.get(url+'tags',timeout=1).ok:break
  except requests.RequestException:time.sleep(.2)
 r=requests.post(url+'chat',json={'model':'qwen2.5:1.5b','stream':False,'messages':[{'role':'user','content':'回答一个字：好'}],'options':{'num_predict':20,'temperature':0,'num_gpu':0}},timeout=75)
 print(r.status_code,r.text[:280],flush=True)
 assert r.ok and r.json()['message']['content']
 print('CPU PASS',flush=True)
finally:p.terminate();p.wait(timeout=6)
