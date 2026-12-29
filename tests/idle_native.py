"""Compare the same headless service with a fresh profile, no models or meetings."""
import os, sys, tempfile, time, statistics
import psutil
from upgrade_local import run

with tempfile.TemporaryDirectory() as tmp:
    start=time.perf_counter()
    with run(sys.argv[1],tmp) as api:
        ready=time.perf_counter()-start
        pid=int(api.pid)
        proc=psutil.Process(pid)
        time.sleep(3)
        def cpu():
            stats=proc.cpu_times()
            return stats.user+stats.system
        initial=cpu()
        samples=[]
        for _ in range(40):
            samples.append(proc.memory_info().rss/1048576)
            time.sleep(.25)
        print('startup',round(ready,3),'median MiB',round(statistics.median(samples),2),
              'peak MiB',round(max(samples),2),'cpu seconds / 10s',round(cpu()-initial,3))
        expected = os.getenv('ECHODESK_NATIVE') != '0'
        assert api('state')['nativeRuntime'] == expected, 'incorrect runtime mode'
