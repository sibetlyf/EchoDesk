"""Exercise the real file input, preview, note and download using only generated data."""
import sys,tempfile,re
from pathlib import Path
from openpyxl import Workbook,load_workbook
from playwright.sync_api import sync_playwright,expect
from upgrade_local import run,root

with tempfile.TemporaryDirectory() as temp,run(sys.argv[1] if len(sys.argv)>1 else '',temp) as api,sync_playwright() as pw:
    src=Path(temp)/'星河项目 · 周会跟进.xlsx'
    book=Workbook()
    s=book.active;s.title='交付进度'
    s.append(['编号','工作项','负责人','进度','验收节点'])
    for i,(task,owner,progress,due) in enumerate([
            ('录音设备联调','林川',1,'已完成'),
            ('导入历史纪要','方圆',.85,'周三'),
            ('客户端回归测试','林川',.72,'周四'),
            ('完成培训材料','周宁',.46,'周五')],1):
        s.append([i,task,owner,progress,due])
        s.cell(i+1,1).number_format='0000'
        s.cell(i+1,4).number_format='0%'
    s=book.create_sheet('本周资源')
    s.append(['事项','投入人日','预计人日','剩余人日'])
    s.append(['客户端回归测试',3,5,'=C2-B2'])
    s.append(['培训材料',2,4,'=C3-B3'])
    s=book.create_sheet('内部草稿');s.sheet_state='hidden';s.append(['暂不发布'])
    book.save(src)
    before=src.read_bytes()
    browser=pw.chromium.launch(channel='msedge',headless=True)
    p=browser.new_page(viewport={'width':1440,'height':980})
    p.set_default_timeout(8000)
    errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(api.base)
    p.get_by_text('跳过引导',exact=True).click()
    def click(name):p.locator('[data-action="'+name+'"]:visible').first.click()
    p.locator('#navigation [data-action=notes]').click()
    click('readOffice')
    p.locator('#docFile').set_input_files(src)
    expect(p.locator('#docOutline option')).to_have_count(3)
    expect(p.locator('.formula16')).to_contain_text('2 个公式没有缓存')
    expect(p.locator('#officePreview')).not_to_contain_text('暂不发布')
    p.locator('#docFind').fill('林川')
    expect(p.locator('#docHits')).to_have_text('1 / 2')
    p.locator('#docFind').press('Enter')
    expect(p.locator('#docHits')).to_have_text('2 / 2')
    p.wait_for_timeout(400)
    p.locator('#dialog').screenshot(path=root/'test-output/office16.png')
    p.locator('#docFind').press('Shift+Enter')
    expect(p.locator('#docHits')).to_have_text('1 / 2')
    p.locator('#docOutline').select_option('1')
    expect(p.locator('.docHit16')).to_have_text('本周资源')
    for width in (1024,680,390):
        p.set_viewport_size({'width':width,'height':740})
        assert p.locator('#dialog').evaluate('d=>d.scrollWidth<=d.clientWidth+1'),width
    p.set_viewport_size({'width':1366,'height':768})
    p.locator('#docFind').fill('不存在')
    expect(p.locator('#docHits')).to_have_text('未找到')
    click('copyOffice')
    expect(p.locator('#note')).to_have_value(re.compile('0001.*72%.*=C2-B2',re.S))
    assert not api('state')['shared']
    click('showOffice')
    p.locator('#docFind').fill('林川')
    with p.expect_download(timeout=16000) as download:p.locator('[data-action=exportOffice][data-id=xlsx]').click()
    dst=Path(temp)/'out.xlsx'
    download.value.save_as(dst)
    copy=load_workbook(dst)
    assert copy.sheetnames==['交付进度','本周资源']
    assert copy.worksheets[0]['A2'].value=='0001' and copy.worksheets[0]['D4'].value==.72
    f=copy.worksheets[1]['D2']
    assert f.value=='=C2-B2' and f.data_type=='s'
    assert src.read_bytes()==before and not errors,errors
    browser.close()
    print('PASS two visible tabs, cache warning, find and navigate, 390/680/1024/1440, private note, safe XLSX download and original unchanged')
