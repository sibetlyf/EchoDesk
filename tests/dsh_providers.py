"""Production DSH and app API with loopback provider responses, no vendor account."""
import json, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from upgrade_local import run

calls=[]
class Provider(BaseHTTPRequestHandler):
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert '旧会私密原文' not in json.dumps(data,ensure_ascii=False)
        options={t.get('function',t)['name'] for t in data['tools']}
        name='memory' if 'memory' in options else 'finish'
        calls.append((self.path,name))
        args=dict(query='北斗图纸')
        fn=dict(name=name,arguments=json.dumps(args))
        if self.path=='/v1/messages':
            body=dict(content=[dict(type='tool_use',name=name,input=args)])
        elif self.path=='/v1/responses':
            body=dict(output=[dict(type='function_call',**fn)])
        else:
            body=dict(choices=[dict(message=dict(tool_calls=[dict(function=fn)]))])
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

with ThreadingHTTPServer(('127.0.0.1',0),Provider) as server,tempfile.TemporaryDirectory() as tmp,run(sys.argv[1] if len(sys.argv)>1 else '',tmp) as api:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    first=api('join',dict(title='北斗图纸',url=''))['id']
    api('room/'+first+'/line',dict(text='北斗图纸旧会私密原文。'))
    api('harness/'+first,dict(op='pin',line=api('state?id='+first)['lines'][0]['id']))
    api('meeting/'+first+'/stop',{})
    mid=api('join',dict(title='北斗图纸',url=''))['id']
    for mode,path in [('chat','chat/completions'),('responses','responses'),('anthropic','messages')]:
        calls.clear()
        api('settings/save',dict(provider='compatible',model='fixture',protocol=mode,planModel=True,
            endpoint=f'http://127.0.0.1:{server.server_port}/v1',key='dummy'))
        result=api('harness/'+mid,dict(op='start',goal='核对上次北斗图纸'))['current']
        for _ in range(100):
            if result['phase']=='已完成':break
            time.sleep(.1)
            result=api('harness/'+mid,dict(id=result['id']))['current']
        assert calls==[('/v1/'+path,n) for n in ['memory','finish']],calls
        step,=result['steps']
        assert step['runtime']=='DSH' and step['mode']=='模型选择' and '旧会私密原文' in str(step)
        print(mode,'PASS')
    server.shutdown()
