"""Compare fixed context budgets on complete recordings, no reference-aligned cuts."""
from long_meeting import load,clean,errors
import numpy as np
import speech, time,sys

for duration in map(int,sys.argv[1:]):
    for i in range(2):
        x,_,ref = load(i)
        start = time.monotonic()
        a = 0
        words = []
        while a<len(x):
            b=min(len(x),a+duration*16000)
            if b<len(x):
                low=b-6*16000
                bins=x[low:b].reshape(60,1600)
                b=low+int(np.argmin((bins*bins).mean(1)))*1600+800
            words.append(speech.transcribe(x[a:b],'zh','','paraformer-zh-2023-09-14'))
            a=b
        print(duration,i,len(ref),errors(ref,clean(''.join(words))),round(time.monotonic()-start,2),flush=True)
