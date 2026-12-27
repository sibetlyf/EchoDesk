"""Offline import to a private, editable Markdown copy. Never opens native apps or updates links."""
from pathlib import Path
from io import BytesIO,StringIO
import csv,re,zipfile,struct
from html.parser import HTMLParser

MAX_BYTES=24*1024**2
MAX_TEXT=220000
def clean(value):
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '',str(value if value is not None else '')).strip()

def table(rows):
    data=[];size=0
    for row in rows:
        cells=[clean(c).replace('\n',' ').replace('|',r'\|') for c in row]
        while cells and not cells[-1]:cells.pop()
        if not cells:continue
        size+=sum(map(len,cells))
        if len(cells)>96 or len(data)>=4000 or size>MAX_TEXT:raise ValueError('表格过大，请拆分工作表再导入')
        data.append(cells)
    if not data:return ''
    width=max(map(len,data))
    if width*len(data)>40000:raise ValueError('请缩小工作表范围')
    data.insert(1,['---']*width)
    return '\n'.join('| '+' | '.join(r+['']*(width-len(r)))+' |' for r in data)

class WebText(HTMLParser):
    def __init__(self):
        super().__init__();self.parts=[];self.skip=0;self.rows=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','iframe','object','template','head'):self.skip+=1
        if self.skip:return
        if tag=='table':self.rows=[]
        elif tag=='tr' and self.rows is not None:self.rows.append([])
        elif tag in ('td','th') and self.rows:self.cell=[]
        elif tag in ('h1','h2','h3','h4'):self.parts.append('\n'+'#'*int(tag[1])+' ')
        elif tag=='li':self.parts.append('\n- ')
        elif tag in ('p','br','div'):self.parts.append('\n')
    def handle_data(self,text):
        if not self.skip:(self.cell if self.cell is not None else self.parts).append(text)
    def handle_endtag(self,tag):
        if tag in ('script','style','iframe','object','template','head'):self.skip=max(0,self.skip-1)
        if self.skip:return
        if tag in ('td','th') and self.cell is not None and self.rows:self.rows[-1].append(''.join(self.cell));self.cell=None
        if tag=='table' and self.rows is not None:self.parts.extend(['\n',table(self.rows),'\n']);self.rows=None
        if tag in ('p','h1','h2','h3','h4','div'):self.parts.append('\n')

def archive_check(raw):
    with zipfile.ZipFile(BytesIO(raw)) as z:
        files=z.infolist()
        if len(files)>3000 or sum(i.file_size for i in files)>90*1024**2:raise ValueError('解压后文档过大')
        for i in files:
            name=i.filename.lower()
            if 'vbaproject' in name or i.flag_bits&1:raise ValueError('不支持宏或加密内容')
            if name.endswith(('.xml','.rels')):
                body=z.read(i).replace(b'\0',b'').upper()
                if b'<!DOCTYPE' in body or b'<!ENTITY' in body:raise ValueError('不支持外部实体')

def old_doc(raw):
    import olefile
    with olefile.OleFileIO(BytesIO(raw)) as ole:
        word=ole.openstream('WordDocument').read()
        if word[11]&1:raise ValueError('请先解除文档加密')
        index=ole.openstream('1Table' if word[11]&2 else '0Table').read()
    start,size=struct.unpack_from('<II',word,418)
    length=struct.unpack_from('<I',word,76)[0]
    clx=index[start:start+size];pos=0
    while clx[pos]==1:pos+=3+struct.unpack_from('<H',clx,pos+1)[0]
    if clx[pos]!=2:raise ValueError('请另存为 DOCX 后导入')
    count=(struct.unpack_from('<I',clx,pos+1)[0]-4)//12
    if not 0<count<=20000 or length>MAX_TEXT:raise ValueError('文档过大或不完整')
    out=[]
    for j in range(count):
        cp,end=struct.unpack_from('<II',clx,pos+5+j*4)
        if cp>=length:break
        ptr=struct.unpack_from('<I',clx,pos+5+4*(count+1)+j*8+2)[0]
        n=max(0,min(length,end)-cp)
        if ptr&0x40000000:
            off=(ptr&0x3fffffff)//2
            out.append(word[off:off+n].decode('cp1252','replace'))
        else:out.append(word[ptr:ptr+2*n].decode('utf-16le','replace'))
    return ''.join(out).replace('\r','\n').replace('\x07',' | ')

def old_ppt(raw):
    import olefile
    with olefile.OleFileIO(BytesIO(raw)) as ole:data=ole.openstream('PowerPoint Document').read()
    def records(i,end,depth):
        if depth>22:raise ValueError('嵌套过深')
        while i+8<=end:
            flags,kind,size=struct.unpack_from('<HHI',data,i);i+=8
            if i+size>end:break
            if flags&15==15:yield from records(i,i+size,depth+1)
            elif kind in (4000,4008):yield data[i:i+size].decode('utf-16le' if kind==4000 else 'cp1252','replace')
            i+=size
    return '\n\n'.join(dict.fromkeys(records(0,len(data),0)))

def read(name,raw):
    ext=Path(name).suffix.lower()
    if not raw or len(raw)>MAX_BYTES:raise ValueError('请选择 24 MB 以内的非空文件')
    if ext in ('.docx','.xlsx','.pptx'):archive_check(raw)
    buf=BytesIO(raw)
    out=[]
    if ext=='.docx':
        from docx import Document
        from docx.table import Table
        for el in Document(buf).iter_inner_content():
            if isinstance(el,Table):
                out.append(table([cell.text for cell in row.cells] for row in el.rows))
            else:
                style=el.style.name if el.style else ''
                level=re.match(r'(?:Heading |标题 )(\d)',style)
                out.append(('#'*min(4,int(level[1]))+' ' if level else '# ' if style=='Title' else '')+el.text)
    elif ext=='.xlsx':
        import openpyxl
        wb=openpyxl.load_workbook(buf,read_only=True,data_only=True,keep_links=False)
        try:
            for sh in wb:
                if sh.sheet_state!='visible':continue
                if (sh.max_column or 1)>96 or (sh.max_row or 1)>4000:raise ValueError('请先将工作表缩小到 4000 行、96 列以内')
                out.extend(['## '+sh.title,table(sh.values)])
        finally:wb.close()
    elif ext=='.xls':
        import xlrd
        book=xlrd.open_workbook(file_contents=raw,on_demand=True)
        try:
            for sh in book.sheets():
                if not sh.visibility:out.extend(['## '+sh.name,table(sh.row_values(i) for i in range(sh.nrows))])
        finally:book.release_resources()
    elif ext=='.pptx':
        from pptx import Presentation
        def shapes(group):
            for s in group:
                if hasattr(s,'shapes'):yield from shapes(s.shapes)
                elif s.has_text_frame:yield s.text
                elif s.has_table:yield table([cell.text for cell in row.cells] for row in s.table.rows)
        for i,slide in enumerate(Presentation(buf).slides):
            out.extend(['## 第 '+str(i+1)+' 页',*shapes(slide.shapes)])
    elif ext=='.doc':out.append(old_doc(raw))
    elif ext=='.ppt':out.append(old_ppt(raw))
    elif ext=='.pdf':
        from pypdf import PdfReader
        doc=PdfReader(buf)
        if doc.is_encrypted or len(doc.pages)>120:raise ValueError('仅支持 120 页以内未加密文本 PDF')
        for i,page in enumerate(doc.pages):
            text=page.extract_text()
            if text.strip():out.extend(['## 第 '+str(i+1)+' 页',text])
    elif ext in ('.md','.markdown','.txt','.html','.htm','.csv','.tsv','.rtf'):
        try:text=raw.decode('utf-8-sig')
        except UnicodeError:text=raw.decode('gb18030','replace')
        if ext in ('.html','.htm'):
            page=WebText();page.feed(text);page.close()
            text=''.join(page.parts)
        if ext in ('.csv','.tsv'):text=table(csv.reader(StringIO(text),delimiter=',' if ext=='.csv' else '\t'))
        if ext=='.rtf':
            from striprtf.striprtf import rtf_to_text
            text=rtf_to_text(text,errors='replace')
        out.append(text)
    else:raise ValueError('暂不支持这种文件类型')
    result='\n\n'.join(clean(x) for x in out if clean(x))
    if len(result)>MAX_TEXT:raise ValueError('内容过长，请分章节导入')
    if not result:raise ValueError('没有可提取的正文，扫描件需要先做文字识别')
    return result

def blocks(body):
    rows=[]
    for line in body.splitlines()+['']:
        if line.startswith('|') and line.endswith('|'):
            cells=[c.strip().replace(r'\|','|') for c in re.split(r'(?<!\\)\|',line[1:-1])]
            if not all(re.fullmatch(':?-+:?',c) for c in cells):rows.append(cells)
            continue
        if rows:
            if max(map(len,rows))>96 or len(rows)>4000:raise ValueError('表格过大')
            yield 'table',rows;rows=[]
        if line.strip():yield ('title' if line.startswith('#') else 'text'),line.lstrip('# ').strip()

def export(title,body,ext):
    body=clean(body);title=clean(title)[:150] or '会议记录'
    if len(body)>MAX_TEXT or not body:raise ValueError('请选择有内容的笔记或纪要，限 22 万字')
    buf=BytesIO()
    if ext=='md':return body.encode('utf8')
    if ext=='docx':
        from docx import Document
        doc=Document();doc.add_heading(title,0)
        for kind,v in blocks(body):
            if kind=='title':doc.add_heading(v,1)
            elif kind=='table':
                t=doc.add_table(rows=0,cols=max(map(len,v)));t.style='Table Grid'
                for r in v:
                    cells=t.add_row().cells
                    for i,x in enumerate(r):cells[i].text=x
            else:doc.add_paragraph(v)
        doc.save(buf)
    elif ext=='xlsx':
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        from openpyxl.utils import get_column_letter
        wb=Workbook();ws=wb.active;ws.title='会议记录';ws.freeze_panes='A2'
        def row(values,header=False):
            ws.append(values)
            for i,x in enumerate(values,1):
                if len(x)>32767:raise ValueError('单元格超长，请拆分段落')
                cell=ws.cell(ws.max_row,i);cell.data_type='s';cell.alignment=Alignment(wrap_text=True,vertical='top')
                if header:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='563188')
                ws.column_dimensions[get_column_letter(i)].width=56 if i==1 else 32
        row([title],True)
        for kind,v in blocks(body):
            if kind=='table':
                for i,r in enumerate(v):row(r,i==0)
            else:row([v],kind=='title')
        wb.save(buf)
    elif ext=='pptx':
        from pptx import Presentation
        from pptx.util import Inches,Pt
        from pptx.dml.color import RGBColor
        deck=Presentation();deck.slide_width=Inches(13.333);deck.slide_height=Inches(7.5)
        heading=title;lines=[]
        def flush():
            if not lines:return
            if len(deck.slides)>=150:raise ValueError('超过 150 页，请拆分导出')
            slide=deck.slides.add_slide(deck.slide_layouts[6])
            fill=slide.background.fill;fill.solid();fill.fore_color.rgb=RGBColor.from_string('15131F')
            for y,h,size,color,text in [(.4,1.05,25,'CEB3FA',heading),(1.65,5.45,18,'F5F2FD','\n'.join(lines))]:
                box=slide.shapes.add_textbox(Inches(.7),Inches(y),Inches(11.95),Inches(h)).text_frame
                box.word_wrap=True;box.text=text
                for par in box.paragraphs:
                    par.font.size=Pt(size);par.font.color.rgb=RGBColor.from_string(color);par.space_after=Pt(6)
            lines.clear()
        for kind,v in blocks(body):
            if kind=='title':
                if not lines and heading!=title:lines.append(heading)
                flush();heading=v;continue
            for txt in ['  ·  '.join(r) for r in v] if kind=='table' else [v]:
                for i in range(0,len(txt),42):
                    lines.append(txt[i:i+42])
                    if len(lines)==10:flush()
        if not lines and not deck.slides:lines.append(heading)
        flush();deck.save(buf)
    else:raise ValueError('不支持的导出格式')
    return buf.getvalue()
