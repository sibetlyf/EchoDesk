"""One bounded, reusable DSH process per worker. Python owns authority and checkpoints."""
import atexit
import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time
from runtime_paths import ROOT

HOME = ROOT / ('dsh' if getattr(sys, 'frozen', False) else 'build/dsh')


class Unavailable(Exception):
    pass


def pump(stream, inbox):
    try:
        while True:
            line = stream.readline(1025)
            if not line or len(line) > 1024:
                break
            inbox.put_nowait(line)
    except (ValueError, OSError, queue.Full):
        pass
    finally:
        try:
            inbox.put_nowait(None)
        except queue.Full:
            pass


class Worker:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.retry = 0
        self.remaining = 0

    def close(self):
        p, self.process = self.process, None
        if p:
            if p.poll() is None:
                p.kill()
            p.wait(timeout=3)
            for stream in (p.stdin,p.stdout):
                try:
                    stream.close()
                except OSError:
                    # A dead Windows child leaves an unflushable buffered pipe.
                    pass

    def send(self, **data):
        try:
            self.process.stdin.write(json.dumps(data).encode('ascii') + b'\n')
            self.process.stdin.flush()
        except (ValueError, OSError) as exc:
            raise Unavailable from exc

    def read(self, op, timeout=1):
        try:
            data = json.loads(self.inbox.get(timeout=timeout))
            if data['op'] == op:
                return data
        except (KeyError, TypeError, ValueError, queue.Empty):
            pass
        raise Unavailable(op)

    def start(self):
        if self.retry > time.monotonic():
            raise Unavailable
        if self.process and self.process.poll() is None and self.remaining:
            return False
        self.close()
        self.inbox = queue.Queue(maxsize=8)
        env = {k: os.environ[k] for k in ('SystemRoot','TEMP','TMP') if k in os.environ}
        try:
            self.process = subprocess.Popen(
                [str(HOME/'node.exe'), '--max-old-space-size=128', str(HOME/'loop.mjs')],
                cwd=HOME, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except OSError as exc:
            raise Unavailable from exc
        threading.Thread(target=pump,args=(self.process.stdout,self.inbox),daemon=True).start()
        self.remaining = 200
        return True

    def request(self, method, serial, timeout=1):
        msg=self.read('mcp',timeout)
        if msg.get('jsonrpc')!='2.0' or msg.get('id')!=serial or msg.get('method')!=method:
            raise Unavailable(method)
        return msg.get('params',{})

    def reply(self, serial, **result):
        self.send(jsonrpc='2.0',id=serial,result=result)

    def run(self, names, plan, execute, *, approved=False):
        with self.lock:
            state = None
            try:
                cold = self.start()
                self.remaining -= 1
                self.send()
                self.request('initialize',1,3 if cold else 1)
                self.reply(1,protocolVersion='2025-06-18',capabilities={'tools':{}},
                           serverInfo=dict(name='echo-local',version='1.12'))
                self.request('notifications/initialized',None)
                self.request('tools/list',2)
                self.reply(2,tools=[dict(name=n,description=n,inputSchema=dict(
                    type='object',properties={},additionalProperties=False)) for n in names])
                for index in range(len(names)+1):
                    data = self.read('plan', 2 if cold and index == 0 else 1)
                    if data.get('after') != ('tool' if index else 'user'):
                        raise Unavailable
                    state = plan()
                    if state['end']:
                        self.send()
                        self.read('done')
                        return
                    self.send(name=state['name'],id='s'+str(index))
                    params=self.request('tools/call',index+3)
                    if params!={'name':state['name'],'arguments':{}} or state['name'] not in names:
                        raise Unavailable
                    result = execute(state,'DSH')
                    state = None
                    if result['end']:
                        self.close()
                        return
                    self.reply(index+3,content=[dict(type='text',text=str(result['count']))])
                raise Unavailable
            except Unavailable:
                self.close()
                if approved:
                    raise ValueError('执行通道中断，请核对实际状态，不会自动重试')
                if self.retry <= time.monotonic():
                    logging.warning('DSH unavailable, continuing locally',exc_info=True)
                    self.retry = time.monotonic()+15
            except BaseException:
                self.close()
                raise
            # Resume from the current proposal or the last committed step. Never retry a tool failure.
            for _ in range(len(names)+1):
                state = state or plan()
                if state['end'] or execute(state,'本机兜底')['end']:
                    return
                state = None
            raise RuntimeError('Agent step limit exceeded')


LANES = {True: Worker(), False: Worker()}
for worker in LANES.values():
    atexit.register(worker.close)

# Write capabilities are never included in the model's tool list. Each invocation
# exposes exactly one closed-over operation. Arguments never come from MCP.
WRITERS={name:Worker() for name in ('approve_task','add_event','join_meeting','voice_reply','write_selection')}
for worker in WRITERS.values():
    atexit.register(worker.close)


def authorized(name, callback):
    result=[]
    def dispatch(state,runtime):
        if result or runtime!='DSH' or state['name']!=name:
            raise ValueError('拒绝重复或不匹配的动作')
        result.append(callback())
        return dict(end=False,count=1)
    WRITERS[name].run([name],lambda:dict(name=name,end=bool(result)),dispatch,approved=True)
    if not result:
        raise ValueError('动作未执行')
    return result[0]
