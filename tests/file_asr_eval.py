import getpass
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from long_meeting import load, base, clean, errors
import file_speech
import review

DIGESTS = ('7312be8c5c34e2cfc5b53812010449023a8c5648565e1908080d481216710c9e',
           '95224cdef7bca327c9c113c4f2d3c38cbfd65f1c61e3aba3235ab399c1466341')

def evaluate(model, i):
    path = sorted(base.glob('*.wav'))[i]
    samples, _, ref = load(i)
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=DIGESTS[i]:
            raise ValueError('Unexpected sample')
    cfg = dict(audioURL='wss://dashscope.aliyuncs.com/api-ws/v1/inference',
               cloudReview=True,cloudAudio=True,audioConsent=True,fileModel=model,
               _audioToken=os.environ['DASHSCOPE_API_KEY'])
    start = time.monotonic()
    payload = file_speech.full(path,cfg)
    rows = review.parse_ali(payload,len(samples))
    text = clean(''.join(r[-1] for r in rows))
    print(model,i,len(rows),len(ref),errors(ref,text),round(time.monotonic()-start,2),round(rows[-1][1]/16000),flush=True)
    (base/f'{model}-{i}.json').write_text(json.dumps(rows),encoding='utf8')

if __name__=='__main__':
    if sys.argv[1:]!=['--public-ali-billable']:raise SystemExit('Explicit paid evaluation only')
    if not os.environ.get('DASHSCOPE_API_KEY'):
        os.environ['DASHSCOPE_API_KEY']=getpass.getpass('Temporary DashScope input: ')
    for model in ['paraformer-v2','fun-asr']:
        for i in range(2):
            try:evaluate(model,i)
            except Exception as ex:
                print(model,i,type(ex).__name__,str(ex)[:65] if type(ex)==ValueError and 'http' not in str(ex).lower() else 'check service',flush=True)
                break
