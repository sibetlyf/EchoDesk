"""Exercise the actual installer in an empty user profile. Always remove our copy."""
from pathlib import Path
import hashlib, json, re, subprocess, tempfile, time, winreg, sys
from upgrade_local import run, root

version=re.search(r'#define AppVersion "([\d.]+)"',(root/'packaging/EchoDesk.iss').read_text('utf-8-sig'))[1]
pkg=root/'release'/f'EchoDesk-Setup-{version}-x64.exe'
base=root/'dist/EchoDesk'
key=r'Software\Microsoft\Windows\CurrentVersion\Uninstall\EchoDesk-x64'
def registered(suffix='_is1'):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key+suffix,0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as k:
            return Path(winreg.QueryValueEx(k,'InstallLocation')[0])
    except FileNotFoundError:return None

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def execute(*args):
    subprocess.run([*args,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'],check=True,timeout=160,
                   creationflags=subprocess.CREATE_NO_WINDOW)

if registered() or registered(''):
    raise SystemExit('Existing installation detected. Use an empty test profile.')
files={p.relative_to(base).as_posix():digest(p) for p in base.rglob('*') if p.is_file() and p.name!='Uninstall.exe'}
with tempfile.TemporaryDirectory(dir=root/'test-output') as folder:
    tmp=Path(folder)
    target=tmp/'测试 路径'/'EchoDesk'
    data=tmp/'data'
    data.mkdir()
    extra=target.parent/'保留.txt'
    target.parent.mkdir()
    extra.write_text('keep')
    try:
        execute(pkg,'/NOICONS','/TASKS=',f'/DIR={target}')
        assert registered()==target,registered()
        assert (target/'unins000.exe').is_file()
        for name,h in files.items():assert digest(target/name)==h,name
        print('PASS Inno Setup custom path, registration and',len(files),'hashes',flush=True)
        subprocess.run([sys.executable,'-X','utf8',root/'tests/native_window.py',target/'EchoDesk.exe'],check=True,timeout=80)
        with run(target/'EchoDesk.exe',str(data)) as api:
            assert api('state')['nativeRuntime'], 'missing native runtime in installed app'
            note=api('notes',dict(title='测试记录',body='独立数据'))
        (target/'_internal/UserGuide.md').unlink()
        execute(pkg,'/NOICONS','/TASKS=')
        assert registered()==target
        assert digest(target/'_internal/UserGuide.md')==files['_internal/UserGuide.md']
        with run(target/'EchoDesk.exe',str(data)) as api:
            assert api('state')['notes'][0]['id']==note['id']
        print('PASS repair in previous location, launch, note',flush=True)
    finally:
        if registered()==target and (target/'unins000.exe').is_file():
            execute(target/'unins000.exe')
            for _ in range(100):
                if not target.exists() and registered() is None:break
                time.sleep(.1)
        assert registered() is None and not target.exists(),(registered(),target)
        assert extra.read_text()=='keep'
    assert (data/'meetings.sqlite').is_file()
    print('PASS removed app and registration, kept data and sibling',flush=True)
(root/'release/inno-tested.json').write_text(json.dumps(dict(installer=digest(pkg),files=files)),encoding='utf8')
