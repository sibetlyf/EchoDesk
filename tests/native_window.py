import os,sys,socket,subprocess,tempfile,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(dir=root/'test-output',ignore_cleanup_errors=True) as tmp:
    folder=Path(tmp)
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    cmd=[str(Path(sys.argv[1]).resolve())] if len(sys.argv)>1 else [sys.executable,'-X','utf8','desktop.py']
    p=subprocess.run(cmd+['--test-window'],cwd=root,env=dict(os.environ,MEETING_DATA=str(folder/'data'),
        MEETING_PORT=str(port),ECHO_MODEL_DIR=str(folder/'models')),timeout=66)
    if p.returncode:
        for name in ['data/app.log','native-webview/startup-error.txt']:
            if (folder/name).exists():print((folder/name).read_text('utf8')[-900:])
        raise AssertionError(p.returncode)
    assert (folder/'native-webview/native-ready').read_text()=='ok'
    time.sleep(1)
    print('PASS native window, rendered navigation, minimize, restore, hide/show, exit')
