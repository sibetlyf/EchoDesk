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
native = Path('native/target/release/echo_core.dll')
assert (base/'_internal/native/echo_core.dll').read_bytes()==native.read_bytes()
assert not (base/'_internal/models').exists()
for name in ['node.exe','loop.mjs','DSH-LICENSE.txt','Node-LICENSE.txt']:
    assert (base/'_internal/dsh'/name).read_bytes()==(Path('build/dsh')/name).read_bytes()
vad=base/'_internal/builtin/vad.onnx'
assert hashlib.sha256(vad.read_bytes()).hexdigest()=='1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3'
assert (base/'_internal/Silero-VAD-LICENSE.txt').is_file()
for path in base.rglob('*'):
    if path==vad and not path.is_symlink():continue
    assert not path.is_symlink() and not path.name.endswith(('.sqlite','.log','.env','.db','.onnx','.gguf','.echomodel')),path
subprocess.run([compiler,'--quiet',str(script)],check=True)
installer=Path('release')/f'EchoDesk-Setup-{version}-x64.exe'
with installer.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
Path('release/SHA256.txt').write_text(digest+'  '+installer.name+'\n',encoding='utf8')
print(installer,installer.stat().st_size,digest)
