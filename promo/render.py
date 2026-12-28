"""Render a deterministic silent MP4 from local captures and Canvas motion graphics."""
import os, sys, subprocess, mimetypes, time, base64
from pathlib import Path
from playwright.sync_api import sync_playwright
import imageio_ffmpeg
root=Path(__file__).resolve().parent
work=root/'work';work.mkdir(exist_ok=True)
release=root.parent/'release'
fps=30
def route(r):
    p=(root/r.request.url.split('127.0.0.1:18914/',1)[-1]).resolve()
    if not p.is_relative_to(root) or not p.is_file():r.abort();return
    r.fulfill(path=p,content_type=mimetypes.guess_type(p)[0] or 'application/octet-stream')
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-timer-throttling'])
    page=browser.new_page(viewport={'width':1920,'height':1080})
    page.on('pageerror',lambda err:print('Renderer error',str(err)[:250],flush=True))
    page.route('**/*', route)
    page.goto('http://127.0.0.1:18914/stage.html')
    page.evaluate('() => window.promise.then(()=>true)')
    def jpeg(t):return base64.b64decode(page.evaluate('t=>window.frame(t)',t))
    if '--preview' in sys.argv:
        for n,t in enumerate([.72,2.93,4.73,5.73,7.5,11.45,14.65,17.1,19.55,22.87,26.12,29.75,31.74,34.61,35.96,38.83]):
            (work/f'frame-{n:02}.jpg').write_bytes(jpeg(t))
        print('preview ready')
    else:
        (release/'EchoDesk-Poster.jpg').write_bytes(jpeg(2.98))
        dest=release/'EchoDesk-Promo-Silent.mp4'
        cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-y','-f','image2pipe','-framerate',str(fps),'-i','-','-vf','scale=in_range=full:out_range=limited:out_color_matrix=bt709,format=yuv420p','-c:v','libx264','-threads','5','-preset','fast','-crf','15','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-an','-movflags','+faststart',str(dest)]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        started=time.perf_counter()
        try:
            for n in range(fps*40):
                proc.stdin.write(jpeg(n/fps))
                if n%(fps*3)==0:print(n,'frames',round(time.perf_counter()-started,2),'s',flush=True)
        finally:
            proc.stdin.close()
            code=proc.wait()
        assert code==0
        print('written',dest,dest.stat().st_size,flush=True)
    browser.close()
