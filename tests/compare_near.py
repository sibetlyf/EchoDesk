"""Full independent headset tracks. Select speech by channel energy, labels only for scoring."""
import re
import time
from pathlib import Path
import numpy as np
import soundfile as sf
from long_meeting import clean, errors
import speech

from isolated_tracks import active_regions

def compare(folder, prefix):
    start=time.monotonic()
    paths=sorted(folder.glob(prefix+'*.wav'))
    assert len(paths)==4
    waves=[sf.read(p,dtype='float32')[0] for p in paths]
    count=min(map(len,waves))//1600
    levels=np.stack([np.sqrt(np.mean(x[:count*1600].reshape(count,-1)**2,axis=1)) for x in waves])
    total=wrong=0
    for channel,path in enumerate(paths):
        words=[]
        for a,b in active_regions(levels,channel):
            words.append(speech.transcribe(waves[channel][a:b],'zh','','paraformer-zh-2023-09-14'))
        ref=clean(''.join(re.findall(r'text = "([^"]*)"',path.with_suffix('.TextGrid').read_text('utf-8-sig'))))
        err=errors(ref,clean(''.join(words)))
        total+=len(ref)
        wrong+=err
        print(prefix,channel,len(ref),err,len(words),flush=True)
    print('near',prefix,total,wrong,round(100*wrong/total,2),round(time.monotonic()-start,2),flush=True)

if __name__=='__main__':
    for name in ['R8001_M8004','R8003_M8001']:
        compare(Path('.scratch/near124'), name)
