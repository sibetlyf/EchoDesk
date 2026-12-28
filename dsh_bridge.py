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

    def run(self, names, plan, execute):
        with self.lock:
            state = None
            try:
                cold = self.start()
                self.remaining -= 1
                self.send(tools=names)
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
                    if self.read('tool').get('name') != state['name']:
                        raise Unavailable
                    result = execute(state,'DSH')
                    state = None
                    if result['end']:
                        self.close()
                        return
                    self.send(count=result['count'])
                raise Unavailable
            except Unavailable:
                self.close()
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
