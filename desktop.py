"""Single-user desktop launcher. All IPC stays on loopback."""
import os,sys,time,threading,webbrowser,subprocess,ctypes,logging
from pathlib import Path
data=Path(os.environ.setdefault("MEETING_DATA",str(Path(os.environ['LOCALAPPDATA'])/'EchoDesk'/'data')))
data.mkdir(parents=True,exist_ok=True)
from logging.handlers import RotatingFileHandler
logging.basicConfig(handlers=[RotatingFileHandler(data/'app.log',maxBytes=900000,backupCount=2,encoding='utf8')],level=logging.WARNING)
logging.getLogger("werkzeug").setLevel(logging.ERROR)
def err(msg):
    logging.error(msg)
    if not set(('--headless','--test-tray','--test-window')).intersection(sys.argv):ctypes.windll.user32.MessageBoxW(0,str(msg),'回声 · EchoDesk',16)
def main():
    import app,requests,re
    if '--validate-asr' in sys.argv:
        import speech
        key=sys.argv[-1]
        if key not in app.model_store.CATALOG:raise ValueError('model')
        m=speech.load_asr(key,'auto');s=m.create_stream()
        s.accept_waveform(16000,speech.np.zeros(16000,dtype='float32'));m.decode_stream(s)
        return
    link='http://127.0.0.1:'+str(app.PORT)
    child=None
    lock=threading.Lock()
    store=data.parent/'native-webview'
    def show(*args):
        nonlocal child
        with lock:
            if child and child.poll() is None:
                import win32gui,win32process
                def visit(hwnd,_):
                    if win32process.GetWindowThreadProcessId(hwnd)[1]==child.pid and win32gui.GetWindowText(hwnd)=='回声 · EchoDesk':
                        win32gui.ShowWindow(hwnd,9 if win32gui.IsIconic(hwnd) else 5)
                        try:win32gui.SetForegroundWindow(hwnd)
                        except Exception:pass
                win32gui.EnumWindows(visit,None)
                return
            from runtime_paths import ROOT
            exe=ROOT/('native' if getattr(sys,'frozen',False) else 'build/native')/'EchoDeskWindow.exe'
            child=subprocess.Popen([str(exe),str(app.PORT),str(store),str(os.getpid())]+
                (['--test-window'] if '--test-window' in sys.argv else []),cwd=exe.parent)
    try:
        token=re.search('name="session" content="([^"]+)"',requests.get(link,timeout=.9).text)
        if token and requests.get(link+'/api/health',headers={'X-Session':token[1]},timeout=.9).json().get('app')=='EchoDesk':
            if '--headless' not in sys.argv:requests.post(link+'/api/activate',headers={'X-Session':token[1]},json={},timeout=3)
            return
    except requests.RequestException:pass
    if '--headless' in sys.argv:
        app.run_server(True)
        return
    app.show_window=show
    import pystray
    from PIL import Image,ImageDraw
    image=Image.new('RGBA',(64,64),(0,0,0,0))
    pen=ImageDraw.Draw(image)
    pen.rounded_rectangle((0,0,63,63),radius=18,fill='#8832e4')
    for x,h in [(12,7),(22,15),(32,10),(42,20),(52,6)]:
        pen.line((x,32-h,x,32+h),fill='white',width=4)
    event=threading.Event()
    def ready(server):
        event.set()
    def serve():
        try:app.run_server(True,ready)
        except BaseException as ex:
            logging.exception("startup")
            err('无法启动本地服务，请检查端口和运行日志。'+str(ex))
    threading.Thread(target=serve,daemon=True).start()
    if not event.wait(15):return
    if '--test-window' in sys.argv:
        show()
        if child.wait(timeout=50) or not (store/'native-ready').exists():raise RuntimeError('Native window test failed')
        return
    def leave(icon,item):
        if app.current:
            icon.notify('请先在会中停止录制，完成整理后再退出。','回声')
            show()
            return
        app.watch.stop.set()
        if app.engine.process and app.engine.process.poll() is None:app.engine.process.terminate()
        icon.stop()
    icon=pystray.Icon('EchoDesk',image,'回声 · 会议助手',menu=pystray.Menu(
        pystray.MenuItem('打开回声',show,default=True),pystray.MenuItem('退出助手',leave)))
    def setup(icon):
        icon.visible=True
        app.watch.notify=lambda m:icon.notify(m,'回声 · 会议助手')
        if '--test-tray' in sys.argv:
            (data/'tray-ready').write_text('ready')
            icon.stop()
        else:show()
    icon.run(setup=setup)
if __name__=='__main__':
    try:main()
    except Exception as e:
        logging.exception("startup")
        err(e)
        sys.exit(1)

