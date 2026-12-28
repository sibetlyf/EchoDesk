import hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import packs,requests


class Download(unittest.TestCase):
    def test_resume_across_attempts(self):
        body=b'complete-file'
        meta=dict(hash=hashlib.sha256(body).hexdigest(),size=len(body))
        calls=[]
        class Response:
            status_code=206
            headers={'Content-Range':'bytes 0-12/13'}
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def raise_for_status(self):pass
            def iter_content(self,n):
                yield body[:4]
                raise requests.ConnectionError()
        def failure(url,headers,**kw):
            calls.append(headers['Range'])
            if len(calls)==1:return Response()
            raise requests.Timeout()
        with tempfile.TemporaryDirectory() as tmp,patch.object(packs,'home',Path(tmp)),patch('time.sleep'),patch.dict(packs.state):
            path=Path(tmp)/'resume'
            with patch.object(requests,'get',side_effect=failure):
                with self.assertRaisesRegex(ValueError,'model.int8.onnx.*超时'):
                    packs.fetch('model.int8.onnx',meta,path,0,13)
            self.assertEqual(calls,['bytes=0-12']+['bytes=4-12']*3)
            self.assertEqual(path.read_bytes(),body[:4])
            r=Response()
            r.headers={'Content-Range':'bytes 4-12/13'}
            r.iter_content=lambda n:iter([body[4:]])
            with patch.object(requests,'get',return_value=r) as get:
                packs.fetch('model.int8.onnx',meta,path,0,13)
                self.assertEqual(get.call_args.kwargs['headers']['Range'],'bytes=4-12')
            self.assertEqual(path.read_bytes(),body)

    def test_mirror_fallback(self):
        payload=b'weights'
        with tempfile.TemporaryDirectory() as tmp,patch.object(packs,'home',Path(tmp)),patch('time.sleep'),patch.dict(packs.state):
            mock=requests.Response()
            mock.status_code=206
            mock.headers['Content-Range']='bytes 0-6/7'
            mock._content=payload
            mock._content_consumed=True
            with patch.object(requests,'get',side_effect=[requests.Timeout(),mock]) as fetch:
                dest=Path(tmp)/'test'
                packs.fetch('model.int8.onnx',dict(size=7,hash=hashlib.sha256(payload).hexdigest()),dest,0,7,'china')
                self.assertEqual(dest.read_bytes(),payload)
                urls=[call.args[0] for call in fetch.call_args_list]
                self.assertNotEqual(*urls)
                self.assertTrue(all(url.startswith('https://modelscope.cn/') for url in urls))
            with self.assertRaises(ValueError):packs.download('speech','untrusted')

    def test_bad_digest_never_installed(self):
        class Invalid:
            status_code=200
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def raise_for_status(self):pass
            def iter_content(self,n):yield b'invalid'
        with tempfile.TemporaryDirectory() as tmp,patch.object(packs,'home',Path(tmp)),patch('time.sleep'),patch.dict(packs.state),patch.object(requests,'get',return_value=Invalid()):
            with patch.dict(packs.specs,{'vad':{'vad.onnx':dict(size=7,hash='0'*64)}}):
                with self.assertRaisesRegex(ValueError,'校验失败'):packs.acquire('vad')
            self.assertFalse((Path(tmp)/'vad.onnx').exists())
