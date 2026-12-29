import requests,tarfile,io,pathlib,soundfile as sf
base=pathlib.Path('.scratch/long122');base.mkdir(exist_ok=True)
u="https://speech-lab-share-data.oss-cn-shanghai.aliyuncs.com/AliMeeting/openlr/Eval_Ali.tar.gz"
if any(base.iterdir()):raise SystemExit("Use an empty benchmark directory")
with requests.get(u,stream=True,timeout=(15,100)) as r:
 print(r.status_code,r.headers.get('Content-Length'),flush=True)
 r.raise_for_status()
 with tarfile.open(fileobj=r.raw,mode='r|gz',bufsize=1024*512) as t:
  for m in t:
   p=base/pathlib.Path(m.name).name
   if not m.isfile():continue
   print(p.name,m.size,flush=True)
   if p.suffix.lower()=='.textgrid' and m.size<3000000:p.write_bytes(t.extractfile(m).read())
   if 'far/' in m.name and p.suffix=='.wav' and len(list(base.glob('*.wav')))<2:
    with t.extractfile(m) as src,open(base/'temp.wav','wb') as dst:
     import shutil
     shutil.copyfileobj(src,dst,1024*1024)
    with sf.SoundFile(base/'temp.wav') as src,sf.SoundFile(p,'w',samplerate=src.samplerate,channels=1,subtype='PCM_16') as dst:
     for block in src.blocks(blocksize=160000,dtype='int16'):dst.write(block[:,0])
    (base/'temp.wav').unlink()
   if len(list(base.glob('*.wav')))>=2 and all(list(base.glob(p.stem+'*.wav')) for p in list(base.glob('*.TextGrid'))[:2]) and len(list(base.glob('*.TextGrid')))>=8:break
   if 'near/' in m.name and len(list(base.glob('*.TextGrid')))>=8:break
