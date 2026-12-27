from pathlib import Path
import tempfile,os,sys,concurrent.futures
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as f:
 os.environ['ECHO_MODEL_DIR']=f
 import packs
 for k in ['vad','people','speech']:
  try:packs.acquire(k);print(k,'PASS',flush=True)
  except Exception as e:print(k,type(e).__name__,str(e)[:120],packs.state,flush=True)
