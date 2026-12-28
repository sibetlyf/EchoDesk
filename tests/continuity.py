"""Local Windows UIA -> Edge -> actual recorder + ASR. Own fixture PID and prerecorded sample only."""
from pathlib import Path
from unittest.mock import patch
import time,threading,tempfile,subprocess,sys,logging
from playwright.sync_api import sync_playwright,expect
from werkzeug.serving import make_server
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import app,callwatch,assistant_tools
if len(sys.argv)>1:callwatch.ROOT=Path(sys.argv[1]).resolve()

sample=root.parent/'meeting-ref/openasr/fixtures/zh_sample.wav'
audio=app.mono(*app.sf.read(sample,dtype='float32'))
class Replay:
    offset=0
    def get_device_info_by_index(self,index):
        return dict(name='测试音轨',isLoopbackDevice=False,maxInputChannels=1,defaultSampleRate=16000)
    def open(self,**kwargs):return self
    def close(self):pass
    def terminate(self):pass
    def read(self,n,**kwargs):
        time.sleep(.065)
        if not app.current or app.current.paused.is_set():return app.np.zeros(n,dtype='float32').tobytes()
        samples=audio[self.offset:self.offset+n];self.offset+=n
        return app.np.pad(samples,(0,n-len(samples))).astype('float32').tobytes()

def eventually(check,limit=14):
    until=time.monotonic()+limit
    while time.monotonic()<until:
        if check():return
        time.sleep(.05)
    raise AssertionError('timeout: '+str(check))

with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    server=make_server('127.0.0.1',0,app.app,threaded=True)
    device=Replay()
    proc=subprocess.Popen([str(root/'test-output/Fixture.exe'),'controlled'],stdout=subprocess.PIPE,stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    def signal(s):
        proc.stdin.write(s.encode()+b'\n');proc.stdin.flush()
        assert proc.stdout.readline().decode().strip()==s
        app.watch.rescan.set()
    handle=int(proc.stdout.readline().strip())
    windows={'wemeet':{'windows':[(handle,'VideoMainWindow','测试窗口')]}}
    browser=pw.chromium.launch(channel='msedge',headless=True)
    with patch.multiple(app,DATA=Path(tmp),DB=Path(tmp)/'case.sqlite',PORT=server.server_port),patch.object(callwatch,'desktop',return_value=windows),patch.object(app.pa,'PyAudio',return_value=device),patch.object(app,'devices',return_value=[dict(name='测试音轨',loop=False,id=0)]):
        app.init()
        with app.db() as c:
            mid=assistant_tools.prepare(c,'星河项目 · 断线接续','echo-room:wemeet:123456789')
            c.execute("update meetings set note='接续前的笔记' where id=?",(mid,))
        signal('waiting')
        watcher=threading.Thread(target=app.watch.loop,daemon=True)
        watcher.start()
        threading.Thread(target=server.serve_forever,daemon=True).start()
        p=browser.new_page(viewport={'width':1440,'height':940})
        p.set_default_timeout(9000)
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
        def action(k):p.locator('[data-action="'+k+'"]:visible').first.click()
        def phase(name):p.locator('#joinStatus[data-phase="'+name+'"]').wait_for()
        try:
            p.goto('http://127.0.0.1:'+str(app.PORT))
            action('library')
            p.locator('[data-action=meeting][data-id="'+mid+'"]').first.click()
            action('recordRoom')
            p.locator('#capture summary').click()
            p.locator('#capture [name=system]').select_option('')
            p.locator('#capture [name=mic]').select_option('0')
            p.locator('#capture [name=consent]').check()
            action('beginRoom')
            phase('pending')
            assert app.watch.states['wemeet']['signal']=='waiting'
            signal('live');phase('active')
            cap=app.current
            assert cap.mid==mid
            expect(p.locator('#levels')).to_contain_text('dBFS')
            eventually(lambda:device.offset>=80000)
            signal('reconnect');phase('gap')
            expect(p.locator('[data-action=resume]').first).to_be_disabled()
            expect(p.locator('#joinStatus')).to_contain_text('接续当前记录')
            expect(p.locator('.dockWait17')).to_be_visible()
            paused=cap.frames['mic']
            p.wait_for_timeout(850)
            assert paused==cap.frames['mic'] and cap.paused.is_set()
            expect(p.locator('body')).not_to_contain_text('通话暂时中断，正在等待原会议恢复')
            p.screenshot(path=root/'test-output/reconnect17.png')
            start=time.monotonic()
            signal('live');phase('active')
            elapsed=time.monotonic()-start
            assert app.current is cap and not cap.paused.is_set()
            eventually(lambda:device.offset>=len(audio)+16000,22)
            # Client process remains alive in the tray with no meeting window.
            hidden=windows['wemeet']['windows']
            windows['wemeet']['windows']=[]
            app.watch.rescan.set()
            eventually(lambda:app.current is None,18)
            assert proc.poll() is None and app.watch.states['wemeet']['signal']=='running'
            print('PASS automatic stop with a resident process and no meeting window')
            with app.db() as c:
                meetings=c.execute('select id,status,note from meetings').fetchall()
                text=''.join(v[0] for v in c.execute('select text from lines where m=? order by start',(mid,)))
                events=[v[0] for v in c.execute('select kind from observations where mid=? order by id',(mid,))]
            expect(p.locator('#joinStatus')).to_be_empty()
            assert len(meetings)==1 and tuple(meetings[0])==(mid,'已整理','接续前的笔记')
            assert '公园' in text and '读书' in text,(text,cap.errors)
            assert events==['bound','suspend','resume','suspend','finish'],events
            # Two invitations on the same platform must offer a choice and preserve the selection.
            with app.db() as c:
                choices=[assistant_tools.prepare(c,'场次 '+str(i),'echo-room:wemeet:'+str(123456700+i),True) for i in range(2)]
            signal('waiting')
            windows['wemeet']['windows']=hidden
            app.watch.rescan.set()
            eventually(lambda:app.watch.states['wemeet']['signal']=='waiting' and app.watch.states['wemeet']['phase']=='idle')
            signal('live')
            eventually(lambda:app.watch.states['wemeet']['signal']=='live' and app.watch.states['wemeet']['phase']=='active')
            p.locator('#navigation [data-action=hub]').click()
            p.locator('#activeCall [data-action=monitorRoom][data-id=wemeet]').click()
            expect(p.locator('#pendingRoom option')).to_have_count(3)
            p.locator('#pendingRoom').select_option(choices[0])
            action('pickRoom')
            expect(p.locator('#capture')).to_be_visible()
            expect(p.locator('#meeting-header')).to_contain_text('场次 0')
            with app.db() as c:
                assert c.execute('select count(*) from meetings').fetchone()[0]==3
            # No recognizer at join time. Replay captured speech and backfill after enabling ASR.
            device.offset=0
            audio=audio*.025
            p.locator('#capture summary').click()
            p.locator('#capture [name=system]').select_option('')
            p.locator('#capture [name=mic]').select_option('0')
            p.locator('#capture [name=consent]').check()
            with patch.object(app.model_store,'ready',return_value=False):
                action('beginRoom')
                expect(p.get_by_text('仅录音 ·',exact=False).first).to_be_visible()
                eventually(lambda:device.offset>=len(audio)+16000,22)
                signal('lobby')
                eventually(lambda:app.current is None,10)
                assert proc.poll() is None and app.watch.states['wemeet']['signal']=='lobby'
                print('PASS auto stop while client stayed open on lobby')
                assert app.audio_path(choices[0],'mic').stat().st_size>len(audio)
                expect(p.locator('[data-action=resumeFile]')).to_be_visible()
            action('resumeFile')
            def restored():
                with app.db() as c:
                    return c.execute("select status from meetings where id=?",(choices[0],)).fetchone()[0]=='已整理'
            eventually(restored)
            with app.db() as c:
                restored_text=''.join(x[0] for x in c.execute('select text from lines where m=? order by start',(choices[0],)))
                assert restored_text.startswith('今天天气非常好') and '公园' in restored_text,restored_text
            print('PASS popup -> record only -> WAV -> actual SenseVoice backfill')
            assert not errors,errors
            print('PASS select one of two invitations, no extra meeting')
            print('PASS UIA + Edge + ASR, waiting, manual recording, gap, stable reconnect, ended, single transcript and note',round(elapsed,3),'s until UI active',events)
        except Exception:
            print('UI errors',errors,'body',p.locator('body').inner_text()[-250:],'signals',app.watch.states.get('wemeet'),app.watch.problem)
            p.screenshot(path=root/'test-output/continuity-failure.png')
            raise
        finally:
            app.watch.stop.set();app.watch.rescan.set();watcher.join(5)
            if app.current:
                app.current.stop.set()
                eventually(lambda:app.current is None)
            browser.close()
            server.shutdown();server.server_close()
            proc.terminate();proc.wait(timeout=5)
