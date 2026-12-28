"""Local video reading library. Never persist media blobs or run actions from captions."""
import html
import json
import math
import re
import uuid
from digest import video_digest

TIME = r'(?:\d+:)?\d{1,2}:\d{2}(?:[.,]\d{1,3})?'
SPAN = re.compile(rf'^({TIME})\s*-->\s*({TIME})')
STAMP = re.compile(rf'^\[?({TIME})\]?\s*(.*)')


def seconds(value):
    total = 0
    for p in str(value).replace(',', '.').split(':'):
        total = total * 60 + float(p)
    if not math.isfinite(total) or not 0 <= total < 604800:
        raise ValueError('时间码超出范围')
    return total


def parse(raw):
    raw = raw.lstrip('\ufeff').strip()
    if len(raw) > 4_000_000:
        raise ValueError('字幕超过 400 万字，请拆分导入')
    if raw.startswith('{') or raw.startswith('[{') or raw.startswith('[\n'):
        obj = json.loads(raw)
        return obj if isinstance(obj, list) else obj.get('body', obj.get('segments', []))
    cues = []
    if '-->' in raw:
        for block in re.split(r'\n\s*\n', raw.replace('\r', '')):
            lines = block.strip().splitlines()
            for i, line in enumerate(lines[:2]):
                m = SPAN.match(line.strip())
                if m:
                    cues.append(dict(start=m[1], end=m[2], text=' '.join(lines[i+1:])))
                    break
    else:
        for line in raw.splitlines():
            m = STAMP.match(line.strip())
            if m:
                cues.append(dict(start=m[1], text=m[2]))
    return cues


def normalize(rows):
    if not isinstance(rows, list) or len(rows) > 30000:
        raise ValueError('请选择不超过 3 万句的字幕')
    out = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('字幕格式不正确')
        at = seconds(row.get('start', row.get('from')))
        end = seconds(row.get('end', row.get('to', at)))
        raw = str(row.get('text', row.get('content', '')))
        tag = re.match(r'<v(?:\.[^ >]+)? ([^>]+)>', raw)
        who = str(row.get('speaker') or (tag[1] if tag else '')).strip()[:64]
        text = html.unescape(re.sub(r'<[^>]{1,100}>', '', raw)).strip()
        if end < at or len(text) > 8000:
            raise ValueError('请核对时间顺序和单句长度')
        if text:
            out.append(dict(start=at, end=end, text=text, speaker=who))
    if not out:
        raise ValueError('没有有效字幕，请提供 SRT、VTT、BCC、JSON 或带时间码的文本')
    result = []
    for row in sorted(out, key=lambda r:r['start']):
        prev = result[-1] if result else None
        if (prev and prev['speaker'] == row['speaker'] and prev['text'] == row['text']
                and row['start'] <= prev['end'] + .15):
            prev['end'] = max(prev['end'], row['end'])
        else:
            result.append(row)
    return result


def library(db, data):
    action = data.get('action', 'list')
    if action == 'import':
        if data.get('url'):
            from video_sources import fetch
            doc = fetch(data['url'].strip(), data.get('lang','zh'))
        else:
            rows = parse(data['raw']) if data.get('raw') else data.get('cues')
            doc = dict(title=str(data.get('title','')).strip()[:180] or '未命名视频',
                       source='本地字幕' if data.get('raw') else '本地转写', url='', cues=rows)
        doc['cues'] = normalize(doc['cues'])
        if sum(len(x['text']) for x in doc['cues']) > 4000000:
            raise ValueError('字幕过长，请拆分导入')
        doc['digest'] = video_digest(doc['cues'])
        doc['id'] = uuid.uuid4().hex
    with db() as c:
        c.execute('create table if not exists video_library(id text primary key,title text,doc text,pinned integer default 0)')
        key = data.get('id')
        if action == 'import':
            c.execute('insert into video_library(id,title,doc) values(?,?,?)',
                      (doc['id'],doc['title'],json.dumps(doc,ensure_ascii=False)))
            return doc
        if action == 'read':
            row = c.execute('select doc from video_library where id=?',(key,)).fetchone()
            if not row:
                raise ValueError('视频笔记已删除')
            return json.loads(row[0])
        if action == 'pin':
            c.execute('update video_library set pinned=1-pinned where id=?',(key,))
        if action == 'delete':
            c.execute('delete from video_library where id=?',(key,))
        return [dict(r) for r in c.execute('select id,title,pinned from video_library order by pinned desc,rowid desc')]


def save_import(db,doc):
    if sum(len(x['text']) for x in doc['cues'])>4000000:
        raise ValueError('字幕过长，请拆分导入')
    import hashlib
    doc['id']=hashlib.sha256(doc['url'].encode()).hexdigest()[:32]
    with db() as c:
        c.execute('create table if not exists video_library(id text primary key,title text,doc text,pinned integer default 0)')
        c.execute('''insert into video_library(id,title,doc) values(?,?,?)
          on conflict(id) do update set title=excluded.title,doc=excluded.doc''',
          (doc['id'],doc['title'],json.dumps(doc,ensure_ascii=False)))
    return doc
