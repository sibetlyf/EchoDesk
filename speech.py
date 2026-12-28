import threading
import model_store
import functools
import math

from runtime_paths import ROOT
import numpy as np

import sherpa_onnx as so
from scipy.signal import resample_poly

MODELS = model_store.BASE
RATE = 16000
# Each native model remains serialized while other model families can run independently.
lock = threading.RLock()
speaker_lock = threading.RLock()
segment_lock = threading.RLock()


@functools.lru_cache(maxsize=2)
def recognizer(language="auto", asr="sensevoice"):
    if not model_store.ready(asr):
        raise ValueError("请先在设置中安装语音模型")
    return load_asr(asr, language)


def load_asr(key, language):
    root = MODELS / key
    if key.startswith("paraformer"):
        return so.OfflineRecognizer.from_paraformer(
            paraformer=str(root / "model.int8.onnx"),
            tokens=str(root / "tokens.txt"),
            num_threads=4,
        )
    if key.startswith("whisper-"):
        suffix = key.split("-")[1]
        return so.OfflineRecognizer.from_whisper(
            encoder=str(root / f"{suffix}-encoder.int8.onnx"),
            decoder=str(root / f"{suffix}-decoder.int8.onnx"),
            tokens=str(root / f"{suffix}-tokens.txt"),
            language=""
            if language == "auto"
            else "zh"
            if language == "yue"
            else language,
            num_threads=4,
            task="transcribe",
        )
    return so.OfflineRecognizer.from_sense_voice(
        model=str(MODELS / "model.int8.onnx"),
        tokens=str(MODELS / "tokens.txt"),
        num_threads=4,
        language=language,
        use_itn=True,
    )


@functools.lru_cache
def extractor():
    config = so.SpeakerEmbeddingExtractorConfig(
        model=str(MODELS / "speaker.onnx"), num_threads=2
    )
    return so.SpeakerEmbeddingExtractor(config)


def downmix(samples):
    """Ignore empty channels and preserve speech when polarity cancels the mix."""
    if samples.shape[1] == 1:
        return samples[:,0]
    if not len(samples):
        return np.empty(0,dtype='float32')
    energy=np.mean(np.square(samples,dtype='float32'),axis=0)
    active=energy>0
    if not active.any():
        return samples[:,0]
    mixed=(samples if active.all() else samples[:,active]).mean(axis=1)
    # Averaging normal uncorrelated channels retains 1/N of mean channel power.
    # Fall back only when destructive cancellation removes most of that power.
    if np.mean(mixed*mixed)<.12*energy[active].mean()/active.sum():
        return samples[:,np.argmax(energy)]
    return mixed


def mono(samples, rate):
    if samples.ndim == 2:
        samples = downmix(samples)
    if rate != RATE:
        divisor = math.gcd(rate, RATE)
        samples = resample_poly(samples, RATE // divisor, rate // divisor)
    return np.ascontiguousarray(samples, dtype="float32")


class RecognitionGain:
    """Per-track peak follower for local ASR only. Never change the archived track."""
    def __init__(self):
        self.peak=0.

    def apply(self,samples):
        if not len(samples):return samples
        self.peak=max(float(np.max(np.abs(samples))),self.peak*.91**(len(samples)/1600))
        scale=max(1.,min(12.,.8/max(self.peak,1e-7)))
        return samples if scale==1. else samples*scale


class SpeechBuffer:
    """Retain original audio before a delayed VAD onset, bounded by the last turn."""
    def __init__(self,vad):
        from collections import deque
        self.vad=vad
        self.history=deque()
        self.total=self.previous=0

    def __getattr__(self,key):
        return getattr(self.vad,key)

    def accept_waveform(self,x):
        self.history.append((self.total,x))
        self.total+=len(x)
        while self.history and self.history[0][0]+len(self.history[0][1])<=self.total-12*RATE:
            self.history.popleft()
        self.vad.accept_waveform(x)

    def extend(self,part):
        from types import SimpleNamespace
        start=part.start
        original=np.asarray(part.samples,dtype='float32')
        onset=original[:RATE//2]
        if not len(onset) or np.mean(onset*onset)>10**(-36/10):return part
        left=max(self.previous,start-int(.8*RATE))
        if left>=start:return part
        prefix=[a[max(0,left-i):start-i] for i,a in self.history if i<start and i+len(a)>left]
        if not prefix:return part
        audio=np.concatenate([*prefix,original])
        return SimpleNamespace(start=start-sum(map(len,prefix)),samples=audio)

    @property
    def front(self):
        return self.extend(self.vad.front)

    @property
    def current_segment(self):
        return self.extend(self.vad.current_segment)

    def pop(self):
        part=self.vad.front
        self.previous=part.start+len(part.samples)
        self.vad.pop()


def detector(silence=.42):
    if not model_store.vad_path():raise ValueError('内置断句文件缺失或损坏，请修复安装')
    config = so.VadModelConfig()
    vad = config.silero_vad
    vad.model = str(model_store.vad_path())
    vad.threshold = 0.45
    vad.min_silence_duration = silence
    vad.min_speech_duration = 0.23
    vad.max_speech_duration = 8
    config.sample_rate = RATE
    return SpeechBuffer(so.VoiceActivityDetector(config, buffer_size_in_seconds=40))


def segments(samples,enhance=False):
    vad = detector()
    step=1600 if enhance else 512
    gain=RecognitionGain()
    for offset in range(0, len(samples), step):
        block=samples[offset:offset+step]
        vad.accept_waveform(gain.apply(block) if enhance else block)
        if offset + step >= len(samples):
            vad.flush()
        while not vad.empty():
            part = vad.front
            yield part.start, np.asarray(part.samples, dtype="float32")
            vad.pop()


def transcribe(samples, language="auto", dictionary="", asr="sensevoice"):
    with lock:
        model = recognizer(language, asr)
        stream = model.create_stream()
        stream.accept_waveform(RATE, samples)
        model.decode_stream(stream)
        value = stream.result.text.strip()
        for line in dictionary.splitlines():
            wrong, sep, right = line.partition("=")
            if sep and wrong.strip() and right.strip():
                value = value.replace(wrong.strip(), right.strip())
        return value


def embedding(samples):
    if not (MODELS/'speaker.onnx').is_file() or len(samples) < RATE * 1.2:
        return None
    with speaker_lock:
        model = extractor()
        stream = model.create_stream()
        stream.accept_waveform(RATE, samples)
        stream.input_finished()
        if not model.is_ready(stream):
            return None
        vector = np.asarray(model.compute(stream), dtype="float32")
        norm = np.linalg.norm(vector)
        if norm > 0 and np.isfinite(norm):
            return vector / norm


def voiceprint(samples):
    if not (MODELS/'speaker.onnx').is_file():raise ValueError('请先在设置中安装声纹与分离组件')
    voiced = [chunk for _, chunk in segments(samples)]
    if sum(map(len, voiced)) < 2 * RATE:
        raise ValueError("有效人声不足 2 秒，请换用安静环境中单人连续说话的片段")
    result = embedding(np.concatenate(voiced))
    if result is None:
        raise ValueError("声纹提取失败")
    return result


def identify(vector, profiles, threshold=0.52):
    if vector is None or not profiles:
        return None, None
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or norm < 1e-6:
        return None, None
    vector = vector / norm
    scores = {}
    for row in profiles:
        try:
            prototype = np.frombuffer(row["vector"], dtype="float32")
        except (TypeError, ValueError):
            continue
        if vector.shape == prototype.shape:
            size = np.linalg.norm(prototype)
            if not np.isfinite(size) or size < 1e-6:
                continue
            prototype = prototype / size
            scores[row["name"]] = max(
                scores.get(row["name"], -1), float(vector @ prototype)
            )
    ranked = sorted(scores.items(), key=lambda pair: -pair[1])
    if not ranked:
        return None, None
    name, score = ranked[0]
    accepted = score >= threshold and (len(ranked) == 1 or score - ranked[1][1] >= 0.08)
    return name if accepted else None, round(score, 3)


@functools.lru_cache
def diarizer():
    segmentation = so.OfflineSpeakerSegmentationModelConfig(
        pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(
            model=str(MODELS / "segmentation.onnx"), window_shift_ratio=0.2
        ),
        num_threads=2,
    )
    config = so.OfflineSpeakerDiarizationConfig(
        segmentation=segmentation,
        embedding=so.SpeakerEmbeddingExtractorConfig(
            model=str(MODELS / "speaker.onnx"), num_threads=2
        ),
        clustering=so.FastClusteringConfig(threshold=0.58),
        min_duration_on=0.3,
        min_duration_off=0.45,
    )
    return so.OfflineSpeakerDiarization(config)


def split_turns(samples):
    for start, audio, _ in attributed_turns(samples):
        yield start, audio


def attributed_turns(samples):
    """Send each sample to ASR once. Reject speaker evidence on mixed segments."""
    if not (MODELS/'segmentation.onnx').is_file() or not (MODELS/'speaker.onnx').is_file() or len(samples) < RATE * 3:
        yield 0, samples, False
        return
    with segment_lock:
        turns = diarizer().process(samples).sort_by_start_time()
    starts = [0]
    for left, right in zip(turns, turns[1:]):
        if left.speaker == right.speaker:
            continue
        cut = int((left.end + right.start) * RATE / 2)
        if cut - starts[-1] >= RATE * 0.55 and len(samples) - cut >= RATE * 0.55:
            starts.append(cut)
    for start, end in zip(starts, starts[1:] + [len(samples)]):
        cover = {}
        for t in turns:
            n = max(0, min(end, int(t.end * RATE)) - max(start, int(t.start * RATE)))
            if n:
                cover[t.speaker] = cover.get(t.speaker, 0) + n
        ranks = sorted(cover.values(), reverse=True)
        mixed = len(ranks) > 1 and ranks[1] > (end - start) * .18
        yield start, samples[start:end], mixed


class SpeakerBank:
    """Anonymous speaker numbers are session-wide, comparisons stay on one track."""

    def __init__(self):
        self.centers = []

    def assign(self, vector, track='file'):
        if vector is None:
            return '未识别'
        matches = sorted(((float(x @ vector), i) for i, (source, x) in enumerate(self.centers)
                          if source == track), reverse=True)
        if matches and matches[0][0] >= .46:
            score, i = matches[0]
            if len(matches) > 1 and score - matches[1][0] < .07:
                return '未识别'
            # A weak borderline match may reuse the label but should not train the center.
            if score >= .52:
                center = self.centers[i][1] * .85 + vector * .15
                self.centers[i] = track, center / np.linalg.norm(center)
        else:
            i = len(self.centers)
            self.centers.append((track, vector))
        return f"发言人 {i+1}"
