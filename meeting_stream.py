"""One bounded ASR worker per track. Capture never waits for network I/O."""
from collections import deque
import queue,threading,time
import numpy as np
from speech_wire import Recognition

RATE=16000
def pcm(x):
    return np.clip(x*32768,-32768,32767).astype('<i2').tobytes()

class Track:
    def __init__(self,cfg,commit,draft,state,missing,connect=Recognition):
        self.cfg,self.connect=cfg,connect
        self.commit,self.draft,self.state,self.missing=commit,draft,state,missing
        self.q=queue.Queue(150)
        self.done=threading.Event()
        self.conn=None
        self.blocks=deque()
        self.start=self.end=self.confirmed=0
        self.retry_at=0
        self.failures=0
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def feed(self,offset,x):
        if self.done.is_set():return
        try:self.q.put_nowait((offset,x))
        except queue.Full:
            self.missing()
            self.done.set()

    def split(self):
        try:self.q.put_nowait(None)
        except queue.Full:self.missing()

    def close(self):
        self.done.set()
        self.thread.join(22)
        if self.thread.is_alive():
            self.missing()
            if self.conn:self.conn.close()

    def listen(self,conn,inbox):
        try:
            while self.conn is conn:
                done,parts=conn.read()
                inbox.put((done,parts))
                if done:return
        except Exception:inbox.put(None)

    def open(self):
        self.state('正在重连' if self.failures else '连接中')
        self.conn=self.connect(self.cfg)
        self.inbox=queue.Queue()
        self.start=self.end
        threading.Thread(target=self.listen,args=(self.conn,self.inbox),daemon=True).start()
        self.state('云端实时')

    def cut(self,a,b):
        chunks=[x[max(0,a-i):b-i] for i,x in self.blocks if i<b and i+len(x)>a]
        return np.concatenate(chunks) if chunks else np.empty(0,dtype='float32')

    def discard(self,b):
        self.confirmed=b
        while self.blocks and self.blocks[0][0]+len(self.blocks[0][1])<=b:self.blocks.popleft()

    def receive(self,closing=False):
        deadline=time.monotonic()+6
        while True:
            try:msg=self.inbox.get(timeout=max(0,deadline-time.monotonic()) if closing else 0)
            except queue.Empty:
                if closing:raise TimeoutError()
                return
            if msg is None:raise ConnectionError()
            done,parts=msg
            for a,b,text,final in parts:
                if not text.strip():continue
                left=max(self.start,self.start+int(a or 0)*16)
                right=min(self.end,self.start+int(b)*16) if b is not None else self.end
                if right<=self.confirmed:continue
                if not final:
                    self.draft(text)
                    continue
                left=max(left,self.confirmed)
                if right<=left:continue
                self.commit(left,self.cut(left,right),text)
                self.draft('')
                self.discard(right)
                self.failures=0
            if done:
                if closing:return
                raise ConnectionError()

    def backup(self):
        if self.end>self.confirmed:
            x=self.cut(self.confirmed,self.end)
            if len(x) and np.max(np.abs(x))>.0001:self.commit(self.confirmed,x,None)
            self.discard(self.end)
        self.draft('')

    def reset(self,failed=False):
        if self.conn:
            if not failed:
                try:
                    self.conn.finish()
                    self.receive(True)
                    self.discard(self.end)
                except Exception:failed=True
            conn,self.conn=self.conn,None
            conn.close()
        if failed:
            self.failures+=1
            self.retry_at=time.monotonic()+min(12,2**min(self.failures,4))
            self.state('断线 · 本地补转')
        self.backup()

    def run(self):
        try:
            while not self.done.is_set() or not self.q.empty():
                try:
                    item=self.q.get(timeout=.04)
                except queue.Empty:
                    if self.conn:
                        try:self.receive()
                        except Exception:self.reset(True)
                    continue
                if item is None:
                    self.reset()
                    continue
                i,x=item
                if self.end!=i:
                    self.reset()
                    self.end=self.confirmed=i
                if not self.conn and time.monotonic()>=self.retry_at:
                    self.backup()
                    try:self.open()
                    except Exception:self.reset(True)
                self.blocks.append((i,x))
                self.end=i+len(x)
                if not self.conn:
                    if self.end-self.confirmed>=4*RATE:self.backup()
                    continue
                try:
                    self.conn.send(pcm(x))
                    self.receive()
                    if self.end-self.confirmed>32*RATE:
                        # Limit the rolling audio cache even during long periods of silence.
                        if np.max(np.abs(self.cut(self.confirmed,self.end)))<.001:
                            self.discard(self.end-2*RATE)
                        else:self.reset(True)
                except Exception:self.reset(True)
            self.reset()
        except Exception:
            if self.conn:self.conn.close()
            self.missing()
