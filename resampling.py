"""Single conversion path shared by capture, archive import and voice playback."""
import numpy as np
import soxr


def resample(samples, source_rate, output_rate):
    data = np.ascontiguousarray(samples, dtype=np.float32)
    if source_rate == output_rate or not len(data):
        return data
    return soxr.resample(data, source_rate, output_rate, quality="HQ")
