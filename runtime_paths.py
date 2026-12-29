from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
import os

# DSH and Playwright share the bundled, pinned Node runtime.
if getattr(sys,"frozen",False):
    os.environ["PLAYWRIGHT_NODEJS_PATH"]=str(ROOT/"dsh"/"node.exe")

MODEL_HOME=Path(os.environ.get('ECHO_MODEL_DIR') or
    (str(Path(os.environ['LOCALAPPDATA'])/'EchoDesk'/'models') if getattr(sys,'frozen',False) else ROOT/'models'))
MODEL_HOME.mkdir(exist_ok=True,parents=True)
