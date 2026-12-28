"""Transport regression tests with no account and no network."""
import gzip,io,queue,time,unittest
from unittest.mock import Mock,patch
import numpy as np
import soundfile as sf
import meeting_stream as m,speech_wire as w,cloud_audio,file_speech,review

class Link:
    def __init__(self):
        self.events=queue.Queue()
        self.sent=[]
    def read(self):
        msg=self.events.get(timeout=3)
        if not msg:raise ConnectionError()
        return msg
    def send(self,x):self.sent.append(x)
    def finish(self):self.events.put((True,[]))
    def close(self):self.events.put(None)

class Stream(unittest.TestCase):
    def until(self,f):
        deadline=time.time()+3
        while time.time()<deadline and not f():time.sleep(.01)
        self.assertTrue(f())

    def test_reconnect(self):
        a,b=Link(),Link()
        factory=Mock(side_effect=[a,b])
        final=[];draft=[];states=[];missing=[]
        track=m.Track({},lambda i,x,t:final.append((i,len(x),t)),draft.append,states.append,lambda:missing.append(1),factory)
        x=np.ones(1600,dtype='float32')*.05
        for i in range(4):track.feed(i*1600,x)
        self.until(lambda:len(a.sent)==4)
        row=(0,200,'你好',True)
        a.events.put((False,[(0,None,'你',False),row,row]))
        a.events.put(None)
        self.until(lambda:len(final)==2)
        track.retry_at=0
        track.feed(6400,x)
        self.until(lambda:b.sent)
        b.events.put((False,[(0,100,'再见',True)]))
        track.close()
        self.assertEqual(final,[(0,3200,'你好'),(3200,3200,None),(6400,1600,'再见')])
        self.assertIn('你',draft)
        self.assertIn('正在重连',states)
        self.assertFalse(missing)

    def test_binary(self):
        sock=Mock()
        payload=dict(result=dict(utterances=[dict(start_time=0,end_time=100,text='开会',definite=True)]))
        sock.recv.return_value=bytes([17,147,17,0])+w.u32(1)+w.field(gzip.compress(w.encode(payload)))
        with patch('websocket.create_connection',return_value=sock) as open_ws:
            rec=w.Recognition(dict(audioURL=w.HOST+w.ASR,audioModel='res',_audioToken='dummy'))
            rec.send(bytes(3200));rec.finish()
            self.assertEqual(rec.read(),(True,[(0,100,'开会',True)]))
            self.assertIn('X-Api-Key: dummy',open_ws.call_args.kwargs['header'])
            self.assertEqual(sock.send_binary.call_args.args[0][1],35)
        self.assertFalse(w.volc(w.HOST+w.ASR+'.invalid'))

    def test_volc_tts(self):
        sock=Mock()
        def msg(code):
            return bytes([17,180 if code==352 else 148,0,0])+w.u32(code)+w.field(b'id')+w.field(bytes(120) if code==352 else b'{}')
        sock.recv.side_effect=map(msg,[50,150,352,352,152])
        with patch.object(w,'ident',return_value='id'),patch.object(w,'connect',return_value=sock):
            self.assertEqual(list(w.speak_chunks('你好',dict(ttsURL=w.HOST+w.TTS,ttsModel='res',ttsVoice='v'))),[bytes(120)]*2)
        self.assertEqual(sock.send_binary.call_count,5)

    def test_no_partial_replay(self):
        def interrupted():
            yield b'12'
            raise TimeoutError()
        with patch.object(w,'speak_chunks',side_effect=[TimeoutError(),iter([b'34'])]):
            self.assertEqual(list(cloud_audio.stream_tts('hi',{})),[b'34'])
        with patch.object(w,'speak_chunks',return_value=interrupted()) as send,self.assertRaises(ValueError):
            list(cloud_audio.stream_tts('hi',{}))
        self.assertEqual(send.call_count,1)

    def test_file(self):
        data=io.BytesIO()
        sf.write(data,np.zeros(32000),16000,format='WAV')
        data.seek(0)
        cfg=dict(cloudReview=True,cloudAudio=True,audioConsent=True,audioURL=w.HOST+w.ASR,_audioToken='dummy')
        response=Mock(headers={'X-Api-Status-Code':'20000000'})
        response.json.return_value=dict(result=dict(utterances=[dict(start_time=100,end_time=1500,text='开会',additions=dict(speaker='1'))]))
        with patch.object(file_speech,'request',return_value=response):
            self.assertEqual(review.parse_ali(file_speech.full(data,cfg),32000),[(1600,24000,'1','开会')])
        with self.assertRaises(ValueError):file_speech.full(data,dict(cfg,cloudReview=False))

    def test_identity(self):
        a,b=np.eye(2,dtype='float32')
        p=review.People([dict(name='A',vector=a.tobytes()),dict(name='B',vector=b.tobytes())],.52)
        rows=[p.append(dict(track='mic'),v,'0') for v in [a,a,None,b]]
        self.assertTrue(all(r['speaker'].startswith('发言人') for r in p.resolve(rows)))
