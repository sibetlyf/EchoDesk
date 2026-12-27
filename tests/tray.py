import sys, os, subprocess, tempfile
from pathlib import Path
with tempfile.TemporaryDirectory() as f:
 p=subprocess.run([str(Path(sys.argv[1]).resolve()),'--test-tray'],env=dict(os.environ,ECHO_MODEL_DIR=str(Path(__file__).resolve().parents[1]/"models"),MEETING_PORT='19885',MEETING_DATA=f),timeout=25,creationflags=subprocess.CREATE_NO_WINDOW)
 if (Path(f)/'app.log').exists():print((Path(f)/'app.log').read_text('utf8')[-500:])
 assert (Path(f)/'tray-ready').is_file() and p.returncode==0,p.returncode
 print('TRAY PASS')
