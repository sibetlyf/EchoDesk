import tarfile,io,soundfile as sf,pathlib
base=pathlib.Path('.scratch/ali28')
base.mkdir(exist_ok=True)
with tarfile.open('.scratch/Eval_Ali.tar.gz','r:gz') as t:
 for m in t:
  if not m.isfile():continue
  p=base/pathlib.Path(m.name).name
  if p.suffix.lower()=='.textgrid':
   p.write_bytes(t.extractfile(m).read())
  if 'far/' in m.name and p.suffix=='.wav':
   data=t.extractfile(m).read(256000*210+256)
   x,sr=sf.read(io.BytesIO(data),frames=16000*210,dtype='int16')
   print(p.name,sr,x.shape,flush=True)
   sf.write(p,x[:,:2],sr)
  if 'near/' in m.name and any(base.glob('*.TextGrid')):break
