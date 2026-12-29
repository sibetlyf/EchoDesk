"""Measure draft arrival to retrieval by a waiting worker, excluding ASR."""
import queue
import statistics
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0,str(Path.cwd()))
from native_core import Dispatch, CompatibleDispatch

def measure(cls):
    q=cls()
    samples=[]
    done=threading.Event()
    def worker():
        while len(samples)<60:
            try:
                track,(_,ts)=q.get()
            except queue.Empty:
                continue
            samples.append((time.perf_counter()-ts)*1000)
            done.set()
    consumer=threading.Thread(target=worker,daemon=True)
    consumer.start()
    for i in range(60):
        time.sleep(.001 + (i*17%33)/1000)
        done.clear()
        q.draft('mic',(i,time.perf_counter()))
        if not done.wait(2): raise TimeoutError('lost draft')
    consumer.join()
    print(cls.__name__, 'median ms', round(statistics.median(samples),3),
          'p95 ms',round(sorted(samples)[56],3))
for cls in (CompatibleDispatch,Dispatch):
    measure(cls)
