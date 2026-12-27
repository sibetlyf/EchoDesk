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
lock = threading.RLock()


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


def mono(samples, rate):
    if samples.ndim == 2:
        samples = samples.mean(axis=1)
    if rate != RATE:
        divisor = math.gcd(rate, RATE)
        samples = resample_poly(samples, RATE // divisor, rate // divisor)
    return np.ascontiguousarray(samples, dtype="float32")


def detector(silence=.42):
    if not (MODELS/'vad.onnx').is_file():raise ValueError('请在设置 → 离线组件安装语音包或断句模型')
    config = so.VadModelConfig()
    vad = config.silero_vad
    vad.model = str(MODELS / "vad.onnx")
    vad.threshold = 0.45
    vad.min_silence_duration = silence
    vad.min_speech_duration = 0.23
    vad.max_speech_duration = 8
    config.sample_rate = RATE
    return so.VoiceActivityDetector(config, buffer_size_in_seconds=40)


def segments(samples):
    vad = detector()
    for offset in range(0, len(samples), 512):
        vad.accept_waveform(samples[offset : offset + 512])
        if offset + 512 >= len(samples):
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
    with lock:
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
    scores = {}
    for row in profiles:
        prototype = np.frombuffer(row["vector"], dtype="float32")
        if vector.shape == prototype.shape:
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
    """Intersect VAD windows with speaker transitions without duplicating overlapped audio."""
    if not (MODELS/'segmentation.onnx').is_file() or not (MODELS/'speaker.onnx').is_file() or len(samples) < RATE * 3:
        yield 0, samples
        return
    with lock:
        turns = diarizer().process(samples).sort_by_start_time()
    start = 0
    for left, right in zip(turns, turns[1:]):
        if left.speaker == right.speaker:
            continue
        cut = int((left.end + right.start) * RATE / 2)
        if cut - start >= RATE * 0.55 and len(samples) - cut >= RATE * 0.55:
            yield start, samples[start:cut]
            start = cut
    yield start, samples[start:]


class SpeakerBank:
    """Session-only anonymous prototypes, shared by tracks of a meeting."""

    def __init__(self):
        self.centers = []

    def assign(self, vector):
        if vector is None:
            return ""
        similarities = [float(x @ vector) for x in self.centers]
        if similarities and max(similarities) >= 0.46:
            i = int(np.argmax(similarities))
            center = self.centers[i] * 0.85 + vector * 0.15
            self.centers[i] = center / np.linalg.norm(center)
        else:
            i = len(self.centers)
            self.centers.append(vector)
        return f"发言人 {i+1}"
