from video_import import adapters,full
import json, unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
i='a'*24
url='https://www.xiaohongshu.com/explore/'+i
class Tests(unittest.TestCase):
 def test_red(self):
    stream={'masterUrl':'https://untrusted.invalid/a.mp4','backupUrls':['https://a.xhscdn.com/b.mp4'],'duration':127500}
    note={'title':'测试','video':{'media':{'stream':{'h264':[stream]}}}}
    html='<script>window.__INITIAL_STATE__='+json.dumps({'note':{'noteDetailMap':{i:{'note':note}}}})+'</script>'
    self.assertEqual(adapters.red_html(url,html,'ua')[1:3],(127.5,stream['backupUrls'][0]))
    with self.assertRaises(ValueError):adapters.red_html(url.replace(i,'b'*24),html,'ua')
 def test_unique(self):
    class Page:
        main_frame=1
        def on(self,_,f):self.f=f
        def goto(self,u,**kw):
            self.url=u
            for src in sources:self.f(NS(status=206,url=src,headers={'content-type':'video/mp4'},request=NS(frame=1)))
        def evaluate(self,*a):return 'ua'
        def wait_for_function(self,*a,**k):pass
        def locator(self,*a):return NS(evaluate_all=lambda *a:[['blob:temp',40]])
        def content(self):return ''
        def title(self):return '测试'
        def close(self):pass
    sources=['https://v.xhscdn.com/a.mp4']
    call=lambda:adapters.platform(NS(new_page=Page),'小红书',url,'zh')
    self.assertEqual(call()[2],sources[0])
    sources.append('https://v.xhscdn.com/b.mp4')
    with self.assertRaises(ValueError):call()
 def test_bili(self):
    u='https://www.bilibili.com/video/BV1Nr4y1P7Pt?p=2'
    def req(endpoint,**k):
        if 'player' in endpoint:
            self.assertEqual(k['params']['cid'],2)
            payload={'data':{'subtitle':{'subtitles':[{'lan':'ai-zh','subtitle_url':'//a.hdslb.com/c'}]}}}
        else:payload={'body':[{'from':0,'to':next(ends),'content':'课堂'}]}
        return NS(status=200,json=lambda:payload)
    with patch('video_sources._read',return_value=json.dumps({'data':{'title':'课','pages':[{},dict(part='2',cid=2,duration=120)]}})):
        for vals in [(10,12),(210,210),(10,10)]:
            ends=iter(vals)
            get=lambda:adapters.bili(NS(request=NS(get=req)),u,'zh')
            if vals==(10,10):self.assertEqual(get()['title'],'课 · 2')
            else:
                with self.assertRaises(ValueError):get()
if __name__=='__main__':unittest.main()
