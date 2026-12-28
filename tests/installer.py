"""Windows setup integration using the shipped assemblies and unique test-only roots."""
from pathlib import Path
from uuid import uuid4
import hashlib, os, time, subprocess, tempfile, winreg, zipfile, shutil
from win32com.client import Dispatch
from upgrade_local import run
root=Path(__file__).resolve().parents[1]
pkg=(root/'release/EchoDesk-Setup-1.9.1-x64.exe').resolve()
old=root/'release/EchoDesk-Setup-1.9.0-x64.exe'
compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

with tempfile.TemporaryDirectory(dir=root/'test-output') as tmp:
    d=Path(tmp)/uuid4().hex
    d.mkdir()
    harness=d/'fixture.exe'
    subprocess.run([str(compiler),'/nologo','/codepage:65001','/platform:x64','/reference:System.Windows.Forms.dll','/out:'+str(harness),str(root/'tests/SetupFixture.cs')],check=True)
    home=d/'Programs/EchoDesk-x64'
    exe=home/'EchoDesk.exe'
    links=[d/x/'回声 EchoDesk.lnk' for x in ('Desktop','Menu')]
    for p in links:p.parent.mkdir()
    def call(cmd,*args,error=None):
        p=subprocess.run([str(harness),cmd,str(pkg),*map(str,args)],capture_output=True,timeout=120)
        msg=p.stderr.decode('utf8','replace')
        if error:
            assert p.returncode==1 and error.encode() in p.stderr,(cmd,msg)
        else:assert p.returncode==0,(cmd,msg)
        return p.stdout.strip()
    def version():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Software\\EchoDeskFixture-'+d.name) as k:
                assert winreg.QueryValueEx(k,'InstallLocation')[0]==str(home)
                assert winreg.QueryValueEx(k,'UninstallString')[0]=='"'+str(home/'Uninstall.exe')+'"'
                return winreg.QueryValueEx(k,'DisplayVersion')[0]
        except FileNotFoundError:return None
    def verify(ver):
        assert version()==ver,version()
        shell=Dispatch('WScript.Shell')
        for p in links:
            assert p.exists() and Path(shell.CreateShortcut(str(p)).TargetPath)==exe
        assert not home.with_suffix('.pending').exists()
        for row in (home/'manifest.sha256').read_text().splitlines():
            assert digest(home/row[66:])==row[:64],row
    def probe(stage):
        token=uuid4().hex
        previous=Path(str(home)+'.previous-'+token)
        pending=home.with_suffix('.pending')
        pending.write_text(token+'\nupgrade\n1.9.0\n')
        # Wait for Windows to release the exited fixture before constructing
        # the artificial halfway state. The real installer calls are never retried.
        started=time.monotonic()
        while True:
            try:
                home.rename(previous)
                break
            except PermissionError:
                if time.monotonic()-started>20:raise
                time.sleep(.3)
        delay=time.monotonic()-started
        if delay>.1:print('Fixture directory release seconds',round(delay,2),flush=True)
        if stage=='switched':
            for name in ('EchoDesk.exe','Uninstall.exe','manifest.sha256','_internal/CallProbe.exe'):
                (home/name).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(previous/name,home/name)
        call('recover')
        assert not pending.exists() and not previous.exists()
        verify('1.9.0')
    try:
        model=d/'EchoDesk/models/sample.onnx'
        model.parent.mkdir(parents=True)
        model.write_bytes(b'preserved')
        data=d/'EchoDesk/data'
        data.mkdir()
        home.mkdir(parents=True)
        with zipfile.ZipFile(old) as z:z.extractall(home)
        call('install',error='IOException')
        call('register')
        verify('1.9.0')
        with run(exe,str(data)) as api:
            note=api('notes',dict(title='升级前笔记',body='保留会议资料'))
            call('install',error='IOException')
            assert api('state')['notes'][0]['id']==note['id']
        call('transient')
        print('PASS short sharing conflict released before timeout')
        call('lock',error='UserGuide.md')
        call('busy',error='IOException')
        print('PASS 1.9.0 live app, file lock, unregistered directory, concurrent setup')
        probe('gap')
        probe('switched')
        print('PASS interrupted before and after second directory move')
        bad=d/'broken.zip'
        with zipfile.ZipFile(bad,'w') as z:
            items=['EchoDesk.exe','Uninstall.exe','_internal/CallProbe.exe']
            z.writestr('manifest.sha256',''.join('0'*64+'  '+x+'\n' for x in items))
            z.writestr('EchoDesk.exe','corrupt')
        call('install',bad,error='IOException')
        verify('1.9.0')
        print('PASS damaged package leaves old build usable')
        links[0].unlink()
        links[0].parent.rmdir()
        links[0].parent.write_text('blocked')
        call('install',error='Exception')
        assert version()=='1.9.0' and exe.exists() and not home.with_suffix('.pending').exists()
        links[0].parent.unlink()
        links[0].parent.mkdir()
        call('register')
        verify('1.9.0')
        print('PASS failed shell integration rolls back directory')
        (home/'personal.txt').write_bytes(b'personal')
        (home/'_internal/UserGuide.md').write_bytes(b'edited')
        assert call('install')
        verify('1.9.1')
        saved,=home.parent.glob('*.previous-*')
        assert (saved/'personal.txt').read_bytes()==b'personal'
        assert (saved/'_internal/UserGuide.md').read_bytes()==b'edited'
        with run(exe,str(data)) as api:assert api('state')['notes'][0]['id']==note['id']
        print('PASS upgraded 1.9.0 to 1.9.1, all digests, real .lnk, registry, edited and extra files')
        call('remove')
        assert not home.exists() and not any(p.exists() for p in links) and version() is None
        assert (data/'meetings.sqlite').is_file() and model.read_bytes()==b'preserved'
        assert not list(home.parent.glob('*.removed-*'))
        call('install')
        verify('1.9.1')
        with run(exe,str(data)) as api:assert api('state')['notes'][0]['id']==note['id']
        print('PASS uninstall, clean install and reopen existing note with independent model')
        (home/'_internal/UserGuide.md').unlink()
        call('install')
        verify('1.9.1')
        print('PASS repair installed build and validate every file')
        call('remove')
        assert not home.exists() and version() is None
        for forbidden in (d.anchor,'relative/path',str(d/'a')+'\\..\\b',str(d/'broken.zip')):
            call('validate',forbidden,error='IOException')
        home=d/'中文 安装'/'回声'
        home.mkdir(parents=True)
        exe=home/'EchoDesk.exe'
        extra=home.parent/'保留.txt'
        extra.write_bytes(b'keep')
        call('form',pkg,home)
        verify('1.9.1')
        with run(exe,str(data)) as api:assert api('state')['notes'][0]['id']==note['id']
        call('install',pkg,home)
        verify('1.9.1')
        call('remove',pkg,home)
        assert not home.exists() and version() is None and extra.read_bytes()==b'keep'
        assert not any(p.exists() for p in links)
        print('PASS form custom Unicode path with spaces, repair, shortcuts, reopen and uninstall')
    finally:call('clean')
