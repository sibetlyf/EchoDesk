"""Export exactly the committed sources twice. Never copy local configuration or working data."""
from pathlib import Path
import hashlib,subprocess,tempfile,zipfile,os,re,sys
root=Path(__file__).resolve().parents[1]
os.chdir(root)
def git(*args,cwd=root):
    return subprocess.check_output(['git',*args],cwd=cwd,encoding='utf-8').strip()
if git('status','--porcelain'):sys.exit('Commit tracked and new sources before packaging.')
version=re.search(r'#define AppVersion "([\d.]+)"',Path('packaging/EchoDesk.iss').read_text('utf-8-sig'))[1]
head=git('rev-parse','HEAD')
ref='v'+version
if git('branch','--show-current')!='main' or git('rev-parse',ref+'^{commit}')!=head:
    sys.exit('Check out the tagged local release on main.')
release=root/'release'
release.mkdir(exist_ok=True)
archive=release/f'EchoDesk-{version}-Source.zip'
bundle=release/f'EchoDesk-{version}.bundle'
wanted=set(git('-c','core.quotePath=false','ls-tree','--full-tree','--name-only','-r','HEAD').splitlines())
assert all(x.split('/')[0] not in ('models','release','node_modules','data','.venv','test-output') for x in wanted)
assert not any(x.endswith(('.sqlite','.db','.log','.onnx','.gguf','.env','.echomodel')) for x in wanted)
git('archive','--format=zip','--prefix=EchoDesk/','--output='+str(archive),'HEAD')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert {f[len('EchoDesk/'):] for f in z.namelist() if not f.endswith('/')}==wanted
    assert head==z.comment.decode('ascii')
git('bundle','create',str(bundle),'HEAD','refs/heads/main','--tags')
git('bundle','verify',str(bundle))
count=git('rev-list','--count','HEAD')
with tempfile.TemporaryDirectory(dir=release) as tmp:
    restored=Path(tmp)/'EchoDesk'
    git('clone','--quiet',str(bundle),str(restored))
    git('fsck','--full',cwd=restored)
    assert git('rev-parse','HEAD',cwd=restored)==head
    assert git('rev-parse',ref+'^{commit}',cwd=restored)==head
    assert git('branch','--show-current',cwd=restored)=='main'
    assert git('rev-list','--count','HEAD',cwd=restored)==count
    assert not git('status','--porcelain',cwd=restored)
(release/f'SHA256-{version}-Source.txt').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n' for p in [archive,bundle]),'utf-8')
print('PASS archive',len(wanted),'files, bundle cloned, git fsck, main and',ref,'at',head,'commits',count)
