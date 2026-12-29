"""Reproducible single-channel, full-length ASR comparisons. No reference timing at inference."""
import json
import sys
import time

import numpy as np
from scipy.signal import butter, sosfilt
from long_meeting import base, load, errors, clean
import speech

RATE = 16000

def windows(x):
    start = 0
    while start < len(x):
        end = min(len(x), start + 18 * RATE)
        if end < len(x):
            low = end - 6 * RATE
            bins = x[low:end].reshape(60, -1)
            end = low + np.argmin((bins ** 2).mean(1)).item() * 1600 + 800
        yield start, end
        start = end

def equalize(x):
    # Suppress low-frequency rumble, then lift quiet passages with bounded gain.
    y = sosfilt(butter(2, 90, fs=RATE, btype="highpass", output="sos"), x)
    width = RATE // 4
    blocks = np.pad(y,(0,(-len(y)) % width)).reshape(-1,width)
    level = np.sqrt(np.mean(blocks**2,axis=1))
    gain = np.clip(0.065 / np.maximum(level, 1e-5), 1, 10)
    smooth = np.interp(np.arange(len(y)), np.arange(len(gain))*width+width//2,gain)
    return np.tanh(y*smooth).astype(np.float32)

def run(i, model, enhance):
    x, _, ref = load(i)
    key = model + ('-gain' if enhance else '-raw')
    begin = time.monotonic()
    out = []
    for a,b in windows(x):
        block = equalize(x[a:b]) if enhance else x[a:b]
        text = speech.transcribe(block,'zh','',model)
        out.append([a,b,'未识别',text])
        if len(out)%40==0:
            print(i,key,len(out),round(time.monotonic()-begin,2),flush=True)
    hypothesis = clean(''.join(t[-1] for t in out))
    print('complete',i,key,len(ref),errors(ref,hypothesis),round(time.monotonic()-begin,2),flush=True)
    (base/f'{key}-{i}.json').write_text(json.dumps(out),encoding='utf8')

if __name__=='__main__':
    if 'fire-red' in sys.argv:
        import sherpa_onnx
        from pathlib import Path
        folder=Path('.scratch/weights124')
        model=sherpa_onnx.OfflineRecognizer.from_fire_red_asr_ctc(
            model=str(folder/'model.int8.onnx'),tokens=str(folder/'tokens.txt'),num_threads=4)
        default=speech.recognizer
        speech.recognizer=lambda lang,key:model if key=='fire-red' else default(lang,key)
    for item in sys.argv[1:]:
        for sample in range(2):
            run(sample,item.removesuffix('+'),item.endswith('+'))
