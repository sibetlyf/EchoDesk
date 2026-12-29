import queue
import threading
import unittest
from unittest.mock import patch
import numpy as np
import default_audio
import native_core as core


class DispatchContract(unittest.TestCase):
    def test_priority_and_replacement(self):
        for dispatch in [core.CompatibleDispatch] + ([core.Dispatch] if core.lib else []):
            q = dispatch()
            q.draft('mic', (1, 'discard'))
            q.draft('system', (1, 'cancel'))
            q.draft('mic', (2, 'latest'))
            q.draft('system')
            for i in range(150):
                q.put_nowait(('mic',i,'done'))
            with self.assertRaises(queue.Full):
                q.put_nowait(('mic',151,'drop'))
            for i in range(150):
                self.assertEqual(q.get(), ('mic',i,'done'))
            self.assertEqual(q.get(),('mic',(2,'latest')))
            self.assertTrue(q.empty())
            self.assertFalse(getattr(q,'_jobs',{}))

    @unittest.skipUnless(core.lib, 'build Rust DLL for native tests')
    def test_concurrent_tracks(self):
        q = core.Dispatch()
        def send(track):
            for i in range(60):
                q.draft(track,(i,'draft'))
                q.put_nowait((track,i,'final'))
            q.draft(track)
        workers = [threading.Thread(target=send,args=(t,)) for t in ['mic','system']]
        for w in workers:w.start()
        finals = {'mic':[], 'system':[]}
        while any(w.is_alive() for w in workers) or not q.empty():
            try:
                job=q.get()
            except queue.Empty:
                continue
            if len(job)==3:
                finals[job[0]].append(job[1])
        for w in workers:w.join()
        for values in finals.values():
            self.assertEqual(values,list(range(60)))
        self.assertFalse(q._jobs)

    @unittest.skipUnless(core.lib, 'build Rust DLL for native tests')
    def test_calendar_interrupt(self):
        seen = threading.Event()
        called = []
        @core.TICK
        def check():
            called.append(1)
            seen.set()
            return 4000 if len(called)==1 else 0
        thread=threading.Thread(target=core.lib.calendar_run,args=(check,))
        thread.start()
        self.assertTrue(seen.wait(1))
        core.lib.calendar_wake()
        thread.join(1)
        self.assertFalse(thread.is_alive())

    @unittest.skipUnless(core.lib, 'requires native calendar')
    def test_calendar_commit_wakes_idle_service(self):
        import app
        from pathlib import Path
        import tempfile
        import time
        stop = threading.Event()
        ready = threading.Event()
        fired = threading.Event()

        def on_due(db, opener, now, join):
            with db() as c:
                row = c.execute("select title from calendar where state='已计划'").fetchone()
            if row and row[0] == 'wakeup':
                fired.set()
            stop.set()

        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'DB',Path(tmp)/'test.db'), \
             patch.object(app.watch, 'stop', stop), patch.object(app,'tick',on_due):
            with app.db() as c:
                c.execute('create table calendar(title text, state text, due text)')
            original=core.TICK
            def instrument(callback):
                def observed():
                    delay=callback()
                    if delay==4000:
                        ready.set()
                    return delay
                return original(observed)
            with patch.object(core,'TICK',instrument):
                worker=threading.Thread(target=app.schedule_loop,daemon=True)
                worker.start()
                try:
                    self.assertTrue(ready.wait(2))
                    time.sleep(.15)
                    with app.db() as c:
                        c.execute("insert into calendar values ('wakeup','已计划','2000-01-01T00:00:00')")
                    self.assertTrue(fired.wait(1.5))
                finally:
                    stop.set()
                    core.lib.calendar_wake()
                    worker.join(2)
                self.assertFalse(worker.is_alive())

    def test_recover_to_compatibility(self):
        with patch.object(core,'lib',object()), patch.object(core,'Endpoint',side_effect=OSError), \
                patch.object(default_audio,'default_endpoint') as device:
            device.return_value.recorder.return_value.record.return_value=np.ones((4800,1),'float32')
            f=default_audio.Follow('mic',native=True)
            try:
                self.assertEqual(len(f.read(4800)),19200)
                self.assertFalse(f.try_native)
            finally:
                f.close()
