"""Generated Office fixtures, no local files or external content."""
from io import BytesIO
import unittest,zipfile
from datetime import datetime
import openpyxl
from docx import Document
from pptx import Presentation
from pptx.util import Inches
import office

class Office(unittest.TestCase):
    def test_formula_results_and_visible_sheets(self):
        wb=openpyxl.Workbook()
        sheet=wb.active;sheet.title='巡检'
        sheet.append(['编号','完成率','日期','待确认','已保存'])
        sheet.append([32,.52,datetime(2026,12,28),'=1+1','=2+3'])
        sheet['C2'].number_format='yyyy-mm-dd'
        sheet['A2'].number_format='00000';sheet['B2'].number_format='0.00%'
        wb.create_sheet('内部草稿').sheet_state='veryHidden'
        wb.create_sheet('跟进').append(['重点'])
        original=BytesIO();wb.save(original)
        fixture=BytesIO()
        with zipfile.ZipFile(original) as src,zipfile.ZipFile(fixture,'w') as dst:
            for name in src.namelist():
                xml=src.read(name)
                if name=='xl/worksheets/sheet1.xml':
                    xml=xml.replace(b'<f>2+3</f><v></v>',b'<f>2+3</f><v>5</v>')
                dst.writestr(name,xml)
        counts={}
        body=office.read('t.xlsx',fixture.getvalue(),counts)
        self.assertEqual(counts,dict(uncomputed=1,cached=1))
        self.assertIn('00032 | 52.00% | 2026-12-28 | =1+1 | 5 |',body)
        restored=openpyxl.load_workbook(BytesIO(office.export('测试',body,'xlsx')))
        self.assertEqual(restored.sheetnames,['巡检','跟进'])
        sh=restored.active
        self.assertEqual(sh.auto_filter.ref,'A1:E2')
        self.assertEqual(sh['A2'].value,'00032')
        self.assertEqual(sh['B2'].number_format,'0.00%')
        self.assertEqual(sh['B2'].value,.52)
        self.assertEqual(sh['D2'].data_type,'s')
        self.assertEqual(sh['D2'].value,'=1+1')

    def test_duplicate_and_invalid_sheet_names(self):
        body=('## 进度/更新\n\n| 任务 |\n| --- |\n| =2+2 |\n\n')*3
        data=office.export('t',body,'xlsx')
        self.assertEqual(openpyxl.load_workbook(BytesIO(data)).sheetnames,['进度_更新','进度_更新 (2)','进度_更新 (3)'])

    def test_document_outline_and_tables(self):
        body='## 周会\n### 任务\n- **李明** 核对 *原话*\n\n来源 | 事项\n:--- | ---:\n[38] | 打包\\|发布<br>回归\n--- | ---\n\n#编号'
        data=office.export('t',body,'docx')
        doc=Document(BytesIO(data))
        self.assertEqual([p.style.name for p in doc.paragraphs],['Title','Heading 2','Heading 3','List Bullet','Normal'])
        self.assertTrue(doc.paragraphs[3].runs[0].bold)
        self.assertEqual(doc.tables[0].cell(1,1).text,'打包|发布\n回归')
        self.assertEqual(len(doc.tables[0].rows),3)
        value=office.read('d.docx',data)
        for item in ('## 周会','### 任务','- **李明** 核对 *原话*','[38]','打包\\|发布<br>回归','#编号'):
            self.assertIn(item,value)

    def test_slides_repeat_headers_and_source(self):
        rows=[['引用','负责人','任务','下个节点','进度','复核','结果']]
        for i in range(31):rows.append([f'[{i}]','方圆','测试','周五','30%','待定','交付'+str(i)])
        body='## 交付\n'+office.table(rows)+'\n\n## 其他'
        doc=Presentation(BytesIO(office.export('t',body,'pptx')))
        tables=[shape for page in doc.slides for shape in page.shapes if shape.has_table]
        self.assertGreaterEqual(len(tables),6)
        output={}
        for shape in tables:
            self.assertLess(shape.top+shape.height,Inches(6.9))
            self.assertEqual(shape.table.cell(0,0).text,'引用')
            for row in list(shape.table.rows)[1:]:
                output.setdefault(row.cells[0].text,[]).extend(c.text for c in list(row.cells)[1:])
        self.assertEqual(output,{r[0]:r[1:] for r in rows[1:]})
        self.assertEqual(doc.slides[-1].shapes[0].text,'其他')

    def test_slides_long_content_and_no_silent_overflow(self):
        body=office.table([['来源','内容'],['[20]','会议'*700+'结束']])
        doc=Presentation(BytesIO(office.export('t',body,'pptx')))
        tables=[shape.table for page in doc.slides for shape in page.shapes if shape.has_table]
        self.assertGreater(len(tables),1)
        self.assertTrue(all(t.cell(1,0).text=='[20]' for t in tables))
        self.assertEqual(''.join(t.cell(1,1).text.replace('\n','') for t in tables),'会议'*700+'结束')
        with self.assertRaisesRegex(ValueError,'表头'):
            office.export('t',office.table([['很长'*500],['第一条']]),'pptx')

    def test_archive_and_caps(self):
        raw=BytesIO()
        with zipfile.ZipFile(raw,'w') as z:z.writestr('xl/vbaProject.bin',b'x')
        with self.assertRaisesRegex(ValueError,'宏'):office.read('m.xlsx',raw.getvalue())
        with self.assertRaisesRegex(ValueError,'表格过大'):office.table([['x']*97])
        with self.assertRaisesRegex(ValueError,'单元格超长'):office.export('t','x'*32768,'xlsx')
