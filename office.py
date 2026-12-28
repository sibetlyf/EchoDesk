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
        cells=[clean(c).replace('\r\n','\n').replace('\n','<br>').replace('|',r'\|') for c in row]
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

def display_cell(cell):
    """Display common numeric formats without evaluating a workbook."""
    from datetime import datetime
    x=cell.value
    if isinstance(x,datetime):
        has_time=re.search(r'[hs]',cell.number_format or '',re.I)
        return x.isoformat(' ') if has_time or x.time().isoformat()!='00:00:00' else x.date().isoformat()
    if type(x) not in (float,int):return x
    fmt=(cell.number_format or '').split(';')[0]
    if re.fullmatch(r'0{2,20}',fmt) and int(x)==x:return f'{int(x):0{len(fmt)}d}'
    match=re.fullmatch(r'(#,##)?0(?:\.(0{1,10}))?(%)?',fmt)
    if not match:return x
    return format(x,(',' if match[1] else '')+'.'+str(len(match[2] or ''))+('%' if match[3] else 'f'))

def workbook_text(raw,stats):
    from openpyxl import load_workbook
    from contextlib import ExitStack,closing
    with ExitStack() as stack:
        def load(values):
            return stack.enter_context(closing(load_workbook(BytesIO(raw),read_only=True,data_only=values,keep_links=False)))
        source=load(False)
        cache=load(True)
        for sheet in source.worksheets:
            if sheet.sheet_state!='visible':continue
            if (sheet.max_column or 1)>96 or (sheet.max_row or 1)>4000:
                raise ValueError('请先将工作表缩小到 4000 行、96 列以内')
            def rows():
                for i,(row,values) in enumerate(zip(sheet,cache[sheet.title],strict=True)):
                    if i>=4000 or len(row)>96:raise ValueError('工作表过大，请拆分后再导入')
                    cells=[]
                    for cell,saved in zip(row,values,strict=True):
                        if cell.data_type!='f':cells.append(display_cell(cell))
                        elif saved.value is not None:
                            cells.append(display_cell(saved))
                            stats['cached']+=1
                        else:
                            text=getattr(cell.value,'text',cell.value)
                            cells.append(text if isinstance(text,str) else '［公式无结果］')
                            stats['uncomputed']+=1
                    yield cells
            yield '## '+clean(sheet.title).replace('\n',' ')
            yield table(rows())

def word_paragraph(el):
    style=el.style.name if el.style else ''
    level=re.match(r'(?:Heading|标题)\s*(\d)',style)
    if level:prefix='#'*min(6,int(level[1]))+' '
    elif style=='Title':prefix='# '
    elif style.startswith('List Bullet'):prefix='- '
    elif style.startswith('List Number'):prefix='1. '
    elif style=='Quote':prefix='> '
    else:prefix=''
    content=[]
    for run in el.iter_inner_content():
        value=run.text
        marker=('**' if getattr(run,'bold',False) else '')+('*' if getattr(run,'italic',False) else '')
        if marker and value.strip():value=re.sub(r'^(\s*)(.*?)(\s*)$',lambda m:m[1]+marker+m[2]+marker+m[3],value,flags=re.S)
        content.append(value)
    return prefix+''.join(content)



def read(name,raw,stats=None):
    if stats is None:stats={}
    stats.update(cached=0,uncomputed=0)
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
                out.append(word_paragraph(el))
    elif ext=='.xlsx':
        out.extend(workbook_text(raw,stats))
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

def split_cells(line):
    line=line.strip()
    if '|' not in line:return []
    if line.startswith('|'):line=line[1:]
    if line.endswith('|') and not line.endswith(r'\|'):line=line[:-1]
    return [re.sub(r'<br\s*/?>','\n',c.strip().replace(r'\|','|'),flags=re.I) for c in re.split(r'(?<!\\)\|',line)]

def blocks(body):
    lines=body.splitlines()+['','']
    i=0
    def starts_table(n):
        div=split_cells(lines[n+1])
        return div and all(re.fullmatch(':?-+:?',c) for c in div) and len(split_cells(lines[n]))==len(div)
    while i<len(lines)-2:
        line=lines[i].strip()
        if starts_table(i):
            rows=[split_cells(line)];i+=2
            while i<len(lines)-2 and '|' in lines[i]:
                rows.append(split_cells(lines[i]));i+=1
            width=max(map(len,rows))
            if width>96 or len(rows)>4000 or width*len(rows)>40000:raise ValueError('表格过大，请拆分再导出')
            yield 'table',rows
            continue
        i+=1
        if not line:continue
        h=re.match(r'^(#{1,6})\s+(.+)',line)
        if h:yield len(h[1]),h[2]
        else:yield 'text',line

def word_export(title,parts,buf):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    doc=Document()
    doc.add_heading(title,0)
    def inline(p,text):
        for x in re.split(r'(\*{3}[^*\n]+\*{3}|\*\*[^*\n]+\*\*|\*[^*\n]+\*)',text):
            if not x:continue
            stars=len(x)-len(x.lstrip('*'))
            if 1<=stars<=3 and x.endswith('*'*stars) and len(x)>stars*2:
                r=p.add_run(x[stars:-stars]);r.italic=stars in (1,3);r.bold=stars>=2
            else:p.add_run(x)
    for kind,v in parts:
        if isinstance(kind,int):inline(doc.add_heading('',kind),v)
        elif kind=='table':
            t=doc.add_table(rows=0,cols=max(map(len,v)));t.style='Table Grid'
            for index,row in enumerate(v):
                native=t.add_row()
                if not index:native._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
                for cell,x in zip(native.cells,row):
                    p=cell.paragraphs[0];inline(p,x)
                    if not index:
                        shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'ECE5FF')
                        cell._tc.get_or_add_tcPr().append(shade)
                        for r in p.runs:r.bold=True
        else:
            prefix=re.match(r'^([-*+]|\d+\.|>)\s+',v)
            style=None
            if prefix:
                style='Quote' if prefix[1]=='>' else 'List Number' if prefix[1].endswith('.') else 'List Bullet'
                v=v[prefix.end():]
            inline(doc.add_paragraph(style=style),v)
    doc.save(buf)

def sheets(parts):
    # A workbook imported as a sequence of H2 sections with only tables.
    if parts and parts[0][0]==2 and all(k in (2,'table') for k,v in parts) and any(k=='table' for k,v in parts):
        groups=[]
        for k,v in parts:
            if k==2:groups.append((v,[]))
            else:groups[-1][1].append((k,v))
        if len(groups)>150:raise ValueError('请分批导出，最多 150 张工作表')
        return groups
    return [('会议记录',parts)]

def workbook_export(title,parts,buf):
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.utils import get_column_letter
    from unicodedata import east_asian_width
    wb=Workbook();wb.remove(wb.active)
    groups=sheets(parts)
    for label,items in groups:
        name=re.sub(r'[\\/*?:\[\]\r\n]','_',label).strip(" '")[:31] or '工作表'
        suffix=1;unique=name
        while unique.casefold() in {v.casefold() for v in wb.sheetnames}:
            suffix+=1
            end=' ('+str(suffix)+')';unique=name[:31-len(end)]+end
        ws=wb.create_sheet(unique)
        ws.freeze_panes='A2'
        widths={}
        def row(values,header=False,numeric=False):
            ws.append(values)
            for i,x in enumerate(values,1):
                if len(x)>32767:raise ValueError('单元格超长，请拆分段落')
                cell=ws.cell(ws.max_row,i)
                cell.data_type='s'
                if numeric and re.fullmatch(r'-?(?:0|[1-9]\d{0,5})(?:\.\d{1,8})?%',x):
                    decimals=len(x[:-1].partition('.')[2])
                    cell.value=float(x[:-1])/100
                    cell.number_format='0'+('.'+'0'*decimals if decimals else '')+'%'
                cell.alignment=Alignment(wrap_text=True,vertical='top')
                if header:
                    cell.font=Font(bold=True,color='FFFFFF')
                    cell.fill=PatternFill('solid',fgColor='563188')
                width=sum(2 if east_asian_width(c) in 'WF' else 1 for c in x[:64])
                widths[i]=max(widths.get(i,16),min(64,width+5))
        if items is parts and not (len(items)==1 and items[0][0]=='table'):row([title],True)
        for kind,v in items:
            if kind=='table':
                for i,r in enumerate(v):row(r,i==0,i>0)
                if len(items)==1 and len(v)>1:ws.auto_filter.ref=ws.dimensions
            else:row([v],kind!='text')
        for i,w in widths.items():ws.column_dimensions[get_column_letter(i)].width=w
    wb.save(buf)


def wrap_units(text,limit):
    from unicodedata import east_asian_width
    for line in text.split('\n'):
        start=width=0
        for i,c in enumerate(line):
            size=2 if east_asian_width(c) in 'WF' or c in 'WM@' else 1
            if width+size>limit:
                yield line[start:i];start=i;width=0
            width+=size
        yield line[start:]

def slides_export(title,parts,buf):
    from pptx import Presentation
    from pptx.util import Inches,Pt
    from pptx.enum.text import MSO_AUTO_SIZE
    from pptx.dml.color import RGBColor
    deck=Presentation();deck.slide_width=Inches(13.333);deck.slide_height=Inches(7.5)
    heading=title
    def style(frame,size,color,bold=False):
        frame.word_wrap=True;frame.auto_size=MSO_AUTO_SIZE.NONE
        for p in frame.paragraphs:
            p.font.name='Microsoft YaHei'
            p.font.bold=bold;p.font.size=Pt(size);p.font.color.rgb=RGBColor.from_string(color)
            p.space_after=Pt(0);p.line_spacing=Pt(round(size*1.4))
    def textbox(slide,y,h,size,color,text):
        box=slide.shapes.add_textbox(Inches(.65),Inches(y),Inches(12),Inches(h)).text_frame
        box.text=text;style(box,size,color)
    def page():
        if len(deck.slides)>=150:raise ValueError('超过 150 页，请拆分导出')
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        fill=slide.background.fill;fill.solid();fill.fore_color.rgb=RGBColor.from_string('15131F')
        textbox(slide,.23,1.15,22,'CEB3FA',heading)
        textbox(slide,6.92,.44,10,'B9AECF',f'ECHODESK    /    {len(deck.slides):02}')
        return slide
    def slide_table(data):
        total=max(map(len,data))
        for start in range(1,max(total,2),4):
            indices=[0,*range(start,min(start+4,total))]
            cols=len(indices);limit=100//cols
            def render():
                slide=page()
                t=slide.shapes.add_table(len(rows),cols,Inches(.7),Inches(1.48),Inches(11.9),Inches(sum(heights))).table
                for i,(row,h) in enumerate(zip(rows,heights)):
                    t.rows[i].height=Inches(h)
                    for j,txt in enumerate(row):
                        c=t.cell(i,j);c.text=txt
                        c.fill.solid();c.fill.fore_color.rgb=RGBColor.from_string('563188' if not i else '262334' if i%2 else '312D42')
                        c.margin_top=c.margin_bottom=Pt(4)
                        style(c.text_frame,13,'F5F2FD',not i)
            def wrap(r):return [list(wrap_units(r[j] if j<len(r) else '',limit)) for j in indices]
            def height(n):return .16+.27*n
            headers=wrap(data[0])
            top=max(map(len,headers))
            if top>8:raise ValueError('表头太长，请缩短列名或改用 Excel 导出')
            first=['\n'.join(x) for x in headers]
            rows=[first];heights=[height(top)]
            for row in data[1:]:
                values=wrap(row)
                length=max(map(len,values))
                chunk=16-top
                for offset in range(0,length,chunk):
                    h=height(min(chunk,length-offset))
                    if sum(heights)+h>5.25:
                        render();rows=[first];heights=[height(top)]
                    section=['\n'.join(x[offset:offset+chunk]) for x in values]
                    if offset and not section[0]:section[0]=values[0][0]
                    rows.append(section)
                    heights.append(h)
            render()
    lines=[];pending=False
    def flush():
        if lines:textbox(page(),1.42,5.35,18,'F5F2FD','\n'.join(lines));lines.clear()
    if len(list(wrap_units(title,60)))>2:
        lines.extend(wrap_units(title,70));heading='会议记录'
    for kind,v in parts:
        if isinstance(kind,int):
            flush()
            if pending:page()
            if len(list(wrap_units(v,60)))>2:
                heading='会议记录';pending=False
            else:
                heading=v;pending=True
                continue
        pending=False
        if kind=='table':flush();slide_table(v)
        else:
            for line in wrap_units(v,70):
                lines.append(line)
                if len(lines)>=12:flush()
    flush()
    if pending or not deck.slides:page()
    deck.save(buf)

def export(title,body,ext):
    body=clean(body);title=clean(title)[:150] or '会议记录'
    if len(body)>MAX_TEXT or not body:raise ValueError('请选择有内容的笔记或纪要，限 22 万字')
    if ext=='md':return body.encode('utf8')
    writer={'docx':word_export,'xlsx':workbook_export,'pptx':slides_export}.get(ext)
    if writer is None:raise ValueError('不支持的导出格式')
    buf=BytesIO()
    writer(title,list(blocks(body)),buf)
    return buf.getvalue()
