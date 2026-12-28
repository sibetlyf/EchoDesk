"""Local synthetic live latency, from submission through persisted completion."""
from pathlib import Path
import sys
import time
import statistics
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_harness import Flow
import app
import engine
import harness

case=Flow()
case.setUp()
try:
    samples=[]
    for i in range(31):
        start=time.perf_counter()
        with app.db() as c:
            rid=harness.submit(c,'b',engine.settings(c),'live')
        while not harness.tick(app.agent,True):
            if time.perf_counter()-start>4:
                raise TimeoutError('Live queue')
            time.sleep(.005)
        samples.append(round((time.perf_counter()-start)*1000))
        result=case.view(rid)
        assert result['phase']=='已完成'
        assert len(result['steps'])==3 and all(x['runtime']=='DSH' for x in result['steps'])
    print('DSH live ms including debounce', 'cold',samples[0],
          'warm median',statistics.median(samples[1:]),'warm p95',sorted(samples[1:])[28])
finally:
    case.doCleanups()
