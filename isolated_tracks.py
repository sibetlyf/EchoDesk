"""Aligned per-participant recordings. Keep the waveform for every participant separate."""
from contextlib import ExitStack
import numpy as np
import soundfile as sf

RATE = 16000
FRAME = 1600
CHANNELS = tuple(f"person{i}" for i in range(1, 9))
TRACKS = ("mic", "system", "file", *CHANNELS)


def envelope(stream):
    """100 ms RMS, streaming memory bounded even for multi-hour recordings."""
    stream.seek(0)
    levels = []
    for block in stream.blocks(FRAME * 300, dtype="float32"):
        n = (-len(block)) % FRAME
        frames = np.pad(block, (0,n)).reshape(-1,FRAME)
        levels.append(np.sqrt(np.mean(frames**2, axis=1)))
    return np.concatenate(levels)


def active_regions(energies, channel):
    level = energies[channel]
    peak = np.maximum(energies.max(axis=0), 1e-8)
    active = (level >= .52 * peak) & (level > max(np.quantile(level,.96)*.06, .001))
    active = np.convolve(active.astype(int),np.ones(3),'same')>=2
    active = np.convolve(active.astype(int),np.ones(7),'same')>0
    at = None
    for j, on in enumerate(np.r_[active,False]):
        if on and at is None:at=j
        if at is not None and not on:
            while j-at > 180:
                stop=at+120+np.argmin(level[at+120:at+180])
                yield at*FRAME,stop*FRAME
                at=stop
            yield at*FRAME,j*FRAME
            at=None


def regions(paths):
    """Do not use transcripts or reference timestamps to decide who spoke."""
    with ExitStack() as stack:
        files = [stack.enter_context(sf.SoundFile(path)) for path in paths.values()]
        if len(files)<2 or min(map(len,files))<RATE:
            raise ValueError("需要至少两条同步的人声录音，每条至少一秒")
        if max(map(len,files))-min(map(len,files)) > RATE:
            raise ValueError("各轨时长相差超过 1 秒，请先对齐起点和时长")
        levels = [envelope(f) for f in files]
        width = max(map(len,levels))
        matrix = np.stack([np.pad(x,(0,width-len(x))) for x in levels])
        plan = []
        for i,key in enumerate(paths):
            for start,end in active_regions(matrix,i):
                end = min(end,len(files[i]))
                if end-start >= FRAME*2:
                    plan.append((int(start),int(end),key))
        return sorted(plan)


def decode(paths, names, cfg, progress):
    import speech
    model = cfg["reviewAsr"] or cfg["asr"]
    plan = regions(paths)
    rows = []
    with ExitStack() as stack:
        files = {k:stack.enter_context(sf.SoundFile(p)) for k,p in paths.items()}
        for i,(start,end,track) in enumerate(plan):
            progress(i/len(plan))
            files[track].seek(start)
            audio = files[track].read(end-start, dtype="float32")
            text = speech.transcribe(audio,cfg["language"],cfg["dictionary"],model)
            if text.strip():
                rows.append(dict(track=track,start=int(start),stop=int(end),speaker=names[track],
                                 text=text,score=None,evidence="独立人声轨 · 声道归属"))
    progress(1)
    if not rows:raise ValueError("未识别到独立人声，请检查轨道与模型")
    return rows
