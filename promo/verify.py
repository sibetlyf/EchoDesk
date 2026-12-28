"""Decode the whole promo, verify duration/fps, and generate review sheets."""
import sys, hashlib, json
from pathlib import Path
import cv2
import numpy as np

root=Path(__file__).resolve().parent
work=root/'work'
work.mkdir(exist_ok=True)
clip=Path(sys.argv[1]) if len(sys.argv)>1 else root.parent/'release'/'EchoDesk-Promo-Silent.mp4'
v=cv2.VideoCapture(str(clip))
assert v.isOpened()
assert (int(v.get(3)),int(v.get(4)))==(1920,1080)
assert abs(v.get(5)-30)<.001
assert int(v.get(7))==1200
codec=''.join(chr((int(v.get(6))>>8*i)&255) for i in range(4))
assert codec in ('h264','avc1'),codec
review={int(round(t*30)) for t in [.72,2.93,4.73,5.73,7.5,11.45,14.65,17.1,19.55,22.87,26.12,29.75,31.74,34.61,35.96,38.83]}
frames=[];n=0;adjacent=0;frozen=0;lo=255;hi=0;prev=None
while True:
    ok,pic=v.read()
    if not ok:break
    if n in review:frames.append(cv2.resize(pic,(640,360),interpolation=cv2.INTER_AREA))
    luma=cv2.cvtColor(cv2.resize(pic,(240,135)),cv2.COLOR_BGR2GRAY)
    if 10<n<1188:
        lo=min(lo,int(luma.max()));hi=max(hi,float(luma.mean()))
        assert luma.std()>4,'flat image at frame %s'%n
        adjacent=adjacent+1 if np.array_equal(luma,prev) else 0
        frozen=max(frozen,adjacent)
    prev=luma;n+=1
v.release()
assert n==1200 and frozen<4
for k in (0,1):
    sheet=np.vstack([np.hstack(frames[i:i+2]) for i in range(8*k,8*k+8,2)])
    cv2.imwrite(str(work/f'qa{k}.jpg'),sheet)
result=dict(codec=codec,decoded=n,seconds=n/30,bytes=clip.stat().st_size,max_identical_neighbors=frozen,min_peak_luma=lo,max_average_luma=round(hi,2),sha256=hashlib.sha256(clip.read_bytes()).hexdigest())
(work/'qa.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(result)
