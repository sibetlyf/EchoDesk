"""Build with the standard Inno Setup 7 toolchain."""
from pathlib import Path
import os, re, subprocess, shutil, hashlib
root=Path(__file__).resolve().parents[1]
os.chdir(root)
script=Path('packaging/EchoDesk.iss')
version=re.search(r'#define AppVersion "([\d.]+)"',script.read_text('utf-8-sig'))[1]
compiler=os.environ.get('ISCC') or shutil.which('ISCC')
if not compiler:
    for directory in [root/'.scratch/is7',Path(os.environ['LOCALAPPDATA'])/'Programs/Inno Setup 7',
                      Path(os.environ['ProgramFiles'])/'Inno Setup 7']:
        if (directory/'ISCC.exe').is_file():
            compiler=str(directory/'ISCC.exe')
            break
if not compiler:raise SystemExit('Install Inno Setup 7 or set ISCC to ISCC.exe')
base=Path('dist/EchoDesk')
assert (base/'_internal/CallProbe.exe').is_file()
assert not (base/'_internal/models').exists()
for name in ['node.exe','loop.mjs','DSH-LICENSE.txt','Node-LICENSE.txt']:
    assert (base/'_internal/dsh'/name).read_bytes()==(Path('build/dsh')/name).read_bytes()
for path in base.rglob('*'):
    assert not path.is_symlink() and not path.name.endswith(('.sqlite','.log','.env','.db','.onnx','.gguf','.echomodel')),path
subprocess.run([compiler,'--quiet',str(script)],check=True)
installer=Path('release')/f'EchoDesk-Setup-{version}-x64.exe'
with installer.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
Path('release/SHA256.txt').write_text(digest+'  '+installer.name+'\n',encoding='utf8')
print(installer,installer.stat().st_size,digest)
