"""Offline generation with the actual local model. No connection to an existing Ollama daemon."""
import sys,os,time,socket,tempfile,json
from pathlib import Path
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    os.environ['ECHO_MODEL_PORT']=str(sock.getsockname()[1])
os.environ['ECHO_MODEL_DIR']=str(root/'models')
import engine,app,surfaces
with tempfile.TemporaryDirectory() as tmp,patch.multiple(app,DATA=Path(tmp),DB=Path(tmp)/'isolated.sqlite'):
    app.init()
    with app.db() as c:
        engine.configure(c,dict(provider='bundled'),True)
        c.execute("insert into meetings(id,title,status) values('demo','发布评审','录制中')")
        for i,text in enumerate(['陈可：星河测试进度目前完成百分之七十。','周宁：上线风险是周五之前还没收到测试机。','吴芳：我负责周四提交回归报告。']):
            app.add_line('demo','system',16000*i,16000*(i+1),text,connection=c)
    actual=engine.chat
    def why(*args,**kwargs):
        raw=actual(*args,**kwargs)
        print('PLAN',raw[:850],flush=True)
        return raw
    try:
        with patch('engine.chat',side_effect=why):
            for goal in ('为这三条发言设计发布核对清单，需要下一步文本输入框、是否通过复选框和评分滑块','按发言人分成三个页签，每个页签标注姓名并放入对应原话'):
                start=time.monotonic()
                result=surfaces.build(app.db,'demo',goal)
                kinds={n['component'] for n in result['packets'][1]['updateComponents']['components']}
                print('SUMMARY',result['source'],result['shown'],round(time.monotonic()-start,2),sorted(kinds),flush=True)
                assert result['source']=='qwen2.5:1.5b' and result['shown']==3
                nodes=result['packets'][1]['updateComponents']['components']
                if '页签' in goal:
                    tabs=next(n for n in nodes if n['component']=='Tabs')['tabs']
                    assert [s['title'] for s in tabs]==['陈可','周宁','吴芳']
                else:
                    assert {'CheckBox','Slider','TextField'}<=kinds
                    assert {'下一步','是否通过','评分'}<={n.get('label') for n in nodes}
    finally:
        if engine.process and engine.process.poll() is None:engine.process.terminate();engine.process.wait(10)
