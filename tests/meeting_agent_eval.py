"""Opt-in replay of public AliMeeting samples fetched by tests/long_fetch.py.
Keep profiles temporary. Never output keys, conversation text or voiceprints.
"""
import argparse
import json
import os
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def recognize(audio):
    import speech
    bank = speech.SpeakerBank()
    for start, part in speech.segments(audio, enhance=True):
        for offset, clip, mixed in speech.attributed_turns(part):
            text = speech.transcribe(clip, 'zh', '', 'paraformer-zh-2023-09-14')
            if text.strip():
                speaker = bank.assign(None if mixed else speech.embedding(clip), 'system')
                yield start+offset, start+offset+len(clip), speaker, text


def run(args):
    import app
    import engine
    import providers
    from long_meeting import load

    for number in range(2):
        audio, reference, _ = load(number)
        for mode in ['audio', 'reference']:
            with tempfile.TemporaryDirectory() as tmp:
                app.DATA = Path(tmp)
                app.DB = app.DATA/'eval.sqlite'
                app.init()
                agent = engine.Agent(app.db)
                settings = dict(engine.DEFAULTS, provider='rules', contextCloud=False)
                if args.cloud:
                    settings.update(provider='ali', endpoint=providers.CLOUD['ali'],
                                    model=args.model, _key=os.environ['DASHSCOPE_API_KEY'])
                agent.config = lambda connection: settings.copy()
                start = time.monotonic()
                rows = list(recognize(audio)) if mode=='audio' else reference
                decoded = time.monotonic()
                with app.db() as db:
                    db.execute("insert into meetings(id,title,status) values('a','项目讨论','已整理')")
                    for a,b,name,text in rows:
                        app.add_line('a','text',a,b,text,speaker=name,connection=db)
                    stamp = engine.snapshot(db,'a')+'/eval'
                    db.execute("insert into reports values('a','整理中','',?)",(stamp,))
                agent.process('a',stamp,settings)
                with app.db() as db:
                    spec = json.loads(db.execute("select spec from report_plan where mid='a'").fetchone()[0])
                    entries = spec.get('analysis',[])
                    if args.cloud and not entries:
                        raise RuntimeError('Missing structured result. Check provider availability.')
                    ids={r[0] for r in db.execute("select id from lines where m='a'")}
                    assert len(ids)==len(rows)
                    assert all(set(e['refs'])<=ids for e in entries)
                    assert db.execute("select count(*) from publications where mid='a'").fetchone()[0]==1
                    print(json.dumps(dict(sample=number,mode=mode,lines=len(rows),
                        decode=round(decoded-start,2),process=round(time.monotonic()-decoded,2),
                        speakers=len(set(r[2] for r in rows)),counts=Counter(e['kind'] for e in entries),
                        events=db.execute('select count(*) from calendar').fetchone()[0]),
                        ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--cloud',action='store_true',
                        help='Send both complete public transcripts and references to DashScope. Incurs usage.')
    parser.add_argument('--model',default='qwen-plus')
    with tempfile.TemporaryDirectory() as isolated:
        os.environ['MEETING_DATA']=isolated
        run(parser.parse_args())
