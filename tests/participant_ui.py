from upgrade_local import run,root
from playwright.sync_api import sync_playwright
from pathlib import Path
import time,sys,tempfile
from long_meeting import clean,errors,load

with tempfile.TemporaryDirectory() as folder,run(sys.argv[1] if len(sys.argv)>1 else '', folder,root/'models') as api,sync_playwright() as pw:
    api('settings/save',dict(asr='paraformer-zh-2023-09-14',language='zh',provider='rules',readingCopy=True,reviewAudio=True,archive=True))
    browser=pw.chromium.launch(channel='msedge',headless=True)
    page=browser.new_page(viewport={'width':1440,'height':900})
    page.goto(api.base)
    page.get_by_text('跳过引导',exact=True).first.click()
    for i,key in enumerate(['R8001_M8004','R8003_M8001']):
        path=Path('.scratch/near124')
        files=sorted(path.glob(key+'*.wav'))
        assert len(files)==4
        page.locator('#navigation [data-action=hub]').click()
        page.locator('[data-action=new]').first.click()
        page.locator('#mode').select_option('participants')
        page.locator('#personFiles').set_input_files(files)
        for j in range(4):page.locator('#trackNames input').nth(j).fill('嘉宾'+str(j+1))
        start=time.monotonic()
        with page.expect_response('**/api/participant-recordings',timeout=90000) as rsp:
            page.locator('[data-action=create]').click()
        assert rsp.value.status==200,rsp.value.status
        mid=rsp.value.json()['id']
        print('imported',i,flush=True)
        for step in range(400):
            data=api('review/'+mid)
            if data['revision'] and data['revision']['phase'] not in ['处理中']:
                print('review',i,data['revision']['phase'],data['revision']['detail'][:55],flush=True)
                if data['readable']:break
                if step>350 or data['revision']['phase']!='已采用':break
            time.sleep(2)
        lines=data['lines']
        assert len(set(x['speaker'] for x in lines))==4 and data['readable']
        _,truth,ref=load(i)
        score=sum(errors(clean(''.join(t for a,b,s,t in truth if s==f.stem.split(key+'_')[1])),clean(''.join(x['text'] for x in lines if x['track']=='person'+str(j+1)))) for j,f in enumerate(files))
        print('complete',i,len(lines),len(ref),score,round(time.monotonic()-start,2),'reading',len(data['readable']),'profiles',len(api('speaker-groups/'+mid)['groups']),flush=True)
    browser.close()
