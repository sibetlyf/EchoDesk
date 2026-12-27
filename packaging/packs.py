"""Emit stand-alone, independently verified optional packs. Never embed weights in the installer."""
from pathlib import Path
import hashlib,zipfile,json,os
root=Path(__file__).resolve().parents[1]
os.chdir(root)
out=Path('release/optional');out.mkdir(exist_ok=True,parents=True)
index={}
for key,files in {'speech':['model.int8.onnx','tokens.txt','vad.onnx'],'people':['speaker.onnx','segmentation.onnx'],'qwen':['ollama'],'whisper':['whisper-tiny'],'voice':['zipvoice']}.items():
 package=out/('EchoDesk-'+key+'.echomodel')
 index[key]={}
 with zipfile.ZipFile(package,'w',compression=zipfile.ZIP_STORED) as z:
  for filename in files:
   asset=Path('models')/filename
   for path in sorted(asset.rglob('*')) if asset.is_dir() else [asset]:
    if not path.is_file():continue
    name=path.relative_to('models').as_posix()
    with path.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
    index[key][name]={'size':path.stat().st_size,'hash':sha}
    z.write(path,name)
  z.writestr('key',key)
 print(package,package.stat().st_size)
Path('optional.json').write_text(json.dumps(index,indent=2),encoding='utf8')

with (out/'SHA256.txt').open('w',encoding='ascii') as f:
 for pkg in sorted(out.glob('*.echomodel')):
  with pkg.open('rb') as src:f.write(hashlib.file_digest(src,'sha256').hexdigest()+'  '+pkg.name+'\n')
