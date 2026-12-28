"""Mux the original instrumental with the validated video. Keep the source unmodified."""
from pathlib import Path
import subprocess,sys,numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
here=Path(__file__).resolve().parent
out=here.parent/'release'
audio=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else here/'assets'/'EchoDesk.wav'
final=out/'EchoDesk-Promo.mp4'
ff=get_ffmpeg_exe()
fx=('atrim=start=1.65,asetpts=PTS-STARTPTS,afade=t=in:d=0.12,afade=t=out:st=36.65:d=1.65,'
    'aecho=0.96:0.91:250|500|1000|1500:0.105|0.08|0.065|0.04,'
    'apad=whole_dur=40,atrim=duration=40,afade=t=out:st=39:d=1')
subprocess.run([ff,'-v','error','-n','-i',str(out/'EchoDesk-Promo-Silent.mp4'),'-i',str(audio),
                '-map','0:v','-map','1:a','-af',fx,'-c:v','copy','-c:a','aac','-b:a','256k',
                '-movflags','+faststart','-metadata','title=回声 · EchoDesk',str(final)],check=True)
pcm=subprocess.check_output([ff,'-v','error','-i',str(final),'-map','0:a','-f','f32le','-ar','48000','-ac','2','pipe:1'])
x=np.frombuffer(pcm,dtype='<f4').reshape(-1,2)
assert 40<=len(x)/48000<=40.025 and np.isfinite(x).all() and abs(x).max()<1
assert abs(x[:48000]).max()>.02 and abs(x[-2400:]).max()<.005
print('Audio duration',len(x)/48000,'sample peak',round(float(abs(x).max()),3))
