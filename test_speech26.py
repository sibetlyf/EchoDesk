"""Cloud voice protocol and credential boundaries. No external requests."""
import io,json,sqlite3,unittest,wave
from unittest.mock import patch
import cloud_audio

class Voice(unittest.TestCase):
    def test_ws(self):
        frames=[]
        class Socket:
            def send(self,raw):frames.append(json.loads(raw))
            def settimeout(self,seconds):pass
            def recv(self):
                value=parts.pop(0)
                if isinstance(value,bytes):return value
                return json.dumps(dict(header=dict(event=value,task_id=frames[0]['header']['task_id'])))
            def close(self,timeout):pass
        parts=['task-started','result-generated',bytes(2400),bytes(2400),'task-finished']
        cfg=dict(cloudTTS=True,ttsURL='wss://dashscope.aliyuncs.com/api-ws/v1/inference',ttsModel='cosyvoice-v2',ttsVoice='longxiaochun',_ttsToken='test-only')
        with patch('websocket.create_connection',return_value=Socket()):
            data=cloud_audio.synth('你好',cfg)
        with wave.open(io.BytesIO(data)) as f:
            self.assertEqual((f.getframerate(),f.getnframes()),(24000,2400))
        self.assertEqual([x['header']['action'] for x in frames],['run-task','continue-task','finish-task'])
        self.assertEqual(frames[1]['payload']['input'],{'text':'你好'})
        self.assertEqual(frames[0]['payload']['function'],'SpeechSynthesizer')
        parts[:]=['task-started','task-failed']
        with patch('websocket.create_connection',return_value=Socket()),self.assertRaises(ValueError):
            cloud_audio.synth('失败',cfg)

    def test_secret(self):
        c=sqlite3.connect(':memory:')
        cloud_audio.setup(c)
        original=dict(cloudTTS=True,ttsURL='https://one.invalid/speech',ttsModel='model',ttsVoice='voice')
        cloud_audio.configure_tts(c,original,{},dict(ttsToken='test-only'),True)
        self.assertNotIn('test-only',str(original))
        self.assertEqual(cloud_audio.tts_private(c,original.copy())['_ttsToken'],'test-only')
        changed=dict(original,ttsURL='https://two.invalid/speech')
        cloud_audio.configure_tts(c,changed,original,{},False)
        self.assertFalse(changed.pop('_ttsToken'))
        cloud_audio.configure_tts(c,changed,original,{},True)
        self.assertFalse(cloud_audio.tts_private(c,changed)['_ttsToken'])
        with self.assertRaises(ValueError):
            cloud_audio.configure_tts(c,dict(original,ttsURL='http://one.invalid/speech'),original,{},True)
        c.close()
