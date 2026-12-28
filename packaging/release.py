"""Assemble a versioned local handoff from a verified package. No publication or uploads."""
from pathlib import Path
from zipfile import ZipFile,ZIP_STORED,ZIP_DEFLATED
import shutil,hashlib,re,os
root=Path(__file__).resolve().parent.parent
os.chdir(root)
rel=Path('release')
version=re.search(r'#define AppVersion "([\d.]+)"',Path('packaging/EchoDesk.iss').read_text('utf-8-sig'))[1]
installer=rel/f'EchoDesk-Setup-{version}-x64.exe'
def sha(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(folder):
    rows=(folder/'SHA256.txt').read_text('utf-8-sig').splitlines()
    for row in rows:
        assert row[:64]==sha(folder/row[66:]),row
    return len(rows)
import json
receipt=json.loads((rel/'inno-tested.json').read_text('utf8'))
assert receipt['installer']==sha(installer)
files=receipt['files']
assert 'EchoDesk.exe' in files and '_internal/CallProbe.exe' in files
for name,h in files.items():assert sha(root/'dist/EchoDesk'/name)==h,name
for name in ['UserGuide.md','RELEASE.md','THIRD_PARTY.md']:
    assert files['_internal/'+name]==sha(name),name
assert files['_internal/guide.html']==sha('build/guide.html')
online=Path('build/guide.html').read_text('utf-8-sig')
offline=online.replace('<script src="/guide.js"></script>','<script>'+Path('docs/guide.js').read_text('utf-8-sig')+'</script>')
assert offline==(rel/'UserGuide.html').read_text('utf-8-sig')
assert files['_internal/guide.js']==sha('docs/guide.js')
assert verify(rel/'optional')==5
docs=['RELEASE.md','TESTS.md','THIRD_PARTY.md','UserGuide.md','UserGuide.html','README.md']
pics=['docs/'+p.name for p in Path('docs').glob('*.png')]+['docs/video-research.md','docs/meeting-benchmark.md','docs/meeting-results.csv']
(rel/'docs').mkdir(exist_ok=True)
for name in docs+pics:
    if name=='UserGuide.html':continue
    shutil.copyfile('packaging/ReleaseReadme.md.in' if name=='README.md' else name,rel/name)
for name in docs:
    if not name.endswith('.md'):continue
    for href in re.findall(r'\]\(([^)]+)\)',(rel/name).read_text('utf-8-sig')):
        if '://' not in href:assert href in [installer.name,*docs,*pics] and (rel/href).exists(),(name,href)
content=[installer.name,*docs,*pics]
checksum=''.join(sha(rel/n)+'  '+n+'\n' for n in content)
assert sha(installer) in (rel/'SHA256.txt').read_text()
assert sha(installer) in (rel/'TESTS.md').read_text()
bundle=rel/f'EchoDesk-{version}-Windows-x64.zip'
with ZipFile(bundle,'w') as z:
    for name in content:z.write(rel/name,name,ZIP_STORED if name.endswith('.exe') else ZIP_DEFLATED)
    z.writestr('SHA256.txt',checksum)
with ZipFile(bundle) as z:
    assert z.testzip() is None
    for row in checksum.splitlines():
        with z.open(row[66:]) as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row[:64]
(rel/f'SHA256-{version}.txt').write_text(checksum+sha(bundle)+'  '+bundle.name+'\n','utf-8')
print('Verified',len(files),'installed files, 5 model packages,',len(content)+1,'handoff files, ZIP',bundle.stat().st_size,sha(bundle))
