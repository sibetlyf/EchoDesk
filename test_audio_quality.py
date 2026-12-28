import unittest
from pathlib import Path
import numpy as np
import speech
import soundfile as sf


class Signal(unittest.TestCase):
    def test_recognition_copy(self):
        gain=speech.RecognitionGain()
        weak=np.full(1600,.002,dtype='float32')
        copy=weak.copy()
        self.assertAlmostEqual(float(gain.apply(weak).max()),.024,places=6)
        np.testing.assert_array_equal(weak,copy)
        normal=np.full(1600,.95,dtype='float32')
        np.testing.assert_array_equal(gain.apply(normal),normal)
        self.assertLess(float(gain.apply(weak).max()),.003)

    def test_channels(self):
        a=np.linspace(-.5,.5,4800,dtype='float32')
        for b in (-a,np.zeros_like(a),a):
            np.testing.assert_allclose(speech.downmix(np.stack((a,b),axis=1)),a)
        b=a[::-1].copy()
        b[:2400]=a[:2400]
        np.testing.assert_allclose(speech.downmix(np.stack((a,b),axis=1)),(a+b)/2)

    def test_bounded_preroll(self):
        from types import SimpleNamespace
        v=speech.SpeechBuffer(SimpleNamespace(accept_waveform=lambda x:None))
        x=np.full(1600,.002,dtype='float32')
        for _ in range(200):v.accept_waveform(x)
        self.assertLessEqual(len(v.history),120)
        v.previous=v.total-3200
        part=SimpleNamespace(start=v.total-1600,samples=x)
        self.assertEqual(v.extend(part).start,v.previous)
        self.assertEqual(len(v.extend(part).samples),3200)
        part.samples=x*100
        self.assertIs(v.extend(part),part)

    def test_quiet_mandarin(self):
        wav=Path(__file__).resolve().parents[1]/'meeting-ref/openasr/fixtures/zh_sample.wav'
        if not wav.exists() or not speech.model_store.ready('sensevoice'):self.skipTest('requires local model and fixture')
        x,sr=sf.read(wav,dtype='float32')
        self.assertEqual(sr,speech.RATE)
        for gain in (1,.025,.0025):
            parts=list(speech.segments(x*gain))
            self.assertTrue(all(a+len(b)<=c for (a,b),(c,_) in zip(parts,parts[1:])))
            self.assertTrue(speech.transcribe(parts[0][1]).startswith('今天天气非常好'))
