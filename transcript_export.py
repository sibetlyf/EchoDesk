"""Read a complete meeting snapshot independently of UI paging and filters."""
import re


def timestamp(samples, subtitle=False):
    seconds, ms = divmod(max(0, samples) // 16, 1000)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    stamp = f'{hours:02}:{minutes:02}:{secs:02}'
    return stamp + (f',{ms:03}' if subtitle else f'.{ms:03}')


def render(c, mid, fmt):
    if fmt not in ('txt','md','srt'):
        raise ValueError('请选择 TXT、Markdown 或 SRT')
    rows = c.execute('select id,start,stop,track,speaker,text from lines where m=? order by start,id',(mid,))
    parts = []
    for n,row in enumerate(rows,1):
        a,b = row['start'],row['stop']
        timed = row['track']!='text' and b>a>=0
        name = row['speaker'] or ('本人' if row['track']=='mic' else '未识别')
        text = row['text']
        if fmt=='srt':
            if not timed:
                raise ValueError('有发言缺少真实起止时间，请使用 TXT 或 Markdown 导出完整逐字稿')
            content = re.sub(r'[\r\n]+',' ',name+'：'+text)
            parts.append(f'{n}\n{timestamp(a,True)} --> {timestamp(b,True)}\n{content}')
        else:
            label = timestamp(a) if timed else f"原文 #{row['id']}"
            line = f'[{label}] {name} · {text}'
            if fmt=='md':
                line = line.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
            parts.append(line)
    if not parts:
        raise ValueError('当前会议还没有逐字稿')
    return ('\n' if fmt=='txt' else '\n\n').join(parts)+'\n'
