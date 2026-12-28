from pathlib import Path
import hashlib,zipfile,shutil,subprocess,os
root=Path(__file__).resolve().parent.parent
os.chdir(root)
source=Path('dist/EchoDesk')
release=Path('release')
release.mkdir(exist_ok=True)
setup=release/'EchoDesk-Setup-1.9.1-x64.exe'
compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
for name,dst in [('SETUP','build/Setup.exe'),('REMOVE','dist/EchoDesk/Uninstall.exe')]:
 subprocess.run([str(compiler),'/nologo','/codepage:65001','/target:winexe','/platform:x64','/define:'+name,'/out:'+str(Path(dst)),
   '/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll',
   '/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll','/reference:Microsoft.CSharp.dll',str(Path('packaging/Setup.cs'))],check=True)
assert (source/'EchoDesk.exe').is_file() and (source/'_internal/CallProbe.exe').is_file()
assert not (source/'_internal/models').exists()
lines=[]
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
with setup.open('wb') as f:
 f.write(Path('build/Setup.exe').read_bytes())
 with zipfile.ZipFile(f,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
  for p in sorted(source.rglob('*')):
   if not p.is_file():continue
   name=p.relative_to(source).as_posix()
   assert not p.is_symlink() and not name.endswith(('.sqlite','.log','.env','.db','.onnx','.gguf','.echomodel')),name
   lines.append(sha(p)+'  '+name)
   z.write(p,name,compress_type=zipfile.ZIP_STORED if p.stat().st_size>80000000 else zipfile.ZIP_DEFLATED,compresslevel=1)
  z.writestr('manifest.sha256','\n'.join(lines)+'\n')
(release/'SHA256.txt').write_text(''.join(sha(f)+'  '+f.name+'\n' for f in sorted(release.glob('EchoDesk-Setup-*-x64.exe'),reverse=True)),'utf-8')
print('OK',setup,setup.stat().st_size,len(lines))
