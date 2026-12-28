"""Build the local, offline Windows repair utility. Never add the embedded weights to Git."""
import os,subprocess,json,hashlib,tempfile
from pathlib import Path

root=Path(__file__).resolve().parents[1]
os.chdir(root)
spec=json.loads(Path('optional.json').read_text('utf8'))['speech']
compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
args=[compiler,'/nologo','/codepage:65001','/target:winexe','/platform:x64','/win32icon:'+str(root/'build/echo.ico'),'/reference:System.Windows.Forms.dll']
for name,meta in spec.items():
    with open('models/'+name,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==meta['hash']
    args.append('/resource:'+str(root/'models'/name)+','+name)
with tempfile.TemporaryDirectory(dir='test-output') as folder:
    path=Path(folder).resolve()
    test=path/'test.exe'
    dest=path/'中文 路径'
    dest.mkdir()
    (dest/'tokens.txt').write_text('old')
    subprocess.run([*args,'/define:TEST','/out:'+str(test),str(root/'packaging/SpeechRepair.cs')],check=True)
    for expected in (3,0):
        p=subprocess.run([test],env=dict(os.environ,ECHO_REPAIR_TEST=str(dest)),timeout=40)
        assert p.returncode==expected,p.returncode
    assert next(dest.glob('tokens.txt.*.bak')).read_text()=='old'
    for name,meta in spec.items():
        with (dest/name).open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==meta['hash']
    print('PASS offline install, backup, idempotence')
out=Path('release/EchoDesk-Speech-Repair-x64.exe')
subprocess.run([*args,'/out:'+str(out),str(root/'packaging/SpeechRepair.cs')],check=True)
with out.open('rb') as f:print(out,out.stat().st_size,hashlib.file_digest(f,'sha256').hexdigest())
