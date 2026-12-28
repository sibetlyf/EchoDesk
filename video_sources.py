"""Read public caption tracks. Never forward credentials or follow redirects."""
import html
import json
import math
import re
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

import requests
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from xml.etree.ElementTree import ParseError


_WAI = 'https://www.w3.org'
_WATCH = 'https://www.youtube.com/watch?v='
_NO_TRACK = '没有可公开读取的字幕，可能需要登录。请导入已有字幕文件。'


class _CaptionError(ValueError):
    pass


def _read(url):
    deadline = time.monotonic() + 16
    with requests.Session() as session:
        session.trust_env = False  # do not attach local .netrc credentials
        with session.get(url, stream=True, timeout=(4, 8), allow_redirects=False,
                         headers={'User-Agent': 'EchoDesk/1.17 PublicCaptions'}) as response:
            if response.status_code != 200:
                raise _CaptionError(f'网站未提供公开字幕（HTTP {response.status_code}），请导入字幕文件。')
            data = bytearray()
            for chunk in response.iter_content(32768):
                if time.monotonic() > deadline:
                    raise _CaptionError('访问网站超时，请稍后重试。')
                if len(data) + len(chunk) > 6 * 1024 * 1024:
                    raise _CaptionError('视频页或字幕超过 6 MB，请改用本地字幕。')
                data.extend(chunk)
            return data.decode('utf-8-sig')


def _parts(url):
    if not isinstance(url, str) or len(url) > 8192 or re.search(r'[\s\\\x00-\x1f\x7f]', url):
        raise _CaptionError('请输入完整的 HTTPS 视频链接。')
    parts = urlsplit(url)
    if parts.scheme != 'https' or not re.fullmatch(r'[a-z0-9.-]+', parts.netloc):
        raise _CaptionError('仅支持已知网站的 HTTPS 视频链接。')
    return parts


def _choose(tracks, lang):
    def rank(track):
        code = track[0].lower().removeprefix('ai-')
        return (code != lang, code.split('-')[0] != lang.split('-')[0],
                track[0].startswith('ai-'))
    if not tracks:
        raise _CaptionError(_NO_TRACK)
    return min(tracks, key=rank)


def _cue(start, end, text, speaker=''):
    start, end = float(start), float(end)
    if not (math.isfinite(end) and 0 <= start <= end <= 7 * 86400):
        raise _CaptionError('字幕时间码无效。')
    return dict(start=start, end=end, text=html.unescape(text).strip(), speaker=speaker)


def _seconds(s):
    parts = s.split(':')
    return float(parts[-1]) + 60 * int(parts[-2]) + (3600 * int(parts[0]) if len(parts) == 3 else 0)


def _vtt(data):
    cues = []
    for block in re.split(r'\n[ \t]*\n+', data.replace('\r', '').strip()):
        lines = block.strip().splitlines()
        if not lines or lines[0].startswith(('NOTE', 'WEBVTT', 'STYLE', 'REGION')):
            continue
        if '-->' not in lines[0]:
            lines.pop(0)
        if not lines:
            continue
        m = re.match(r'([\d:.]+)\s*-->\s*([\d:.]+)', lines[0])
        if m:
            text = ' '.join(lines[1:])
            speaker = re.match(r'<v(?:\.[^ >]+)? ([^>]+)>', text)
            cues.append(_cue(_seconds(m[1]), _seconds(m[2]), re.sub(r'<[^>]*>', '', text),
                             speaker[1] if speaker else ''))
    return cues


class _Tracks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tracks = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'track' and a.get('kind') in ('captions', 'subtitles') and a.get('src'):
            self.tracks.append((a.get('srclang') or '', a['src']))


def _wai(url, lang):
    path = _parts(url).path
    link = _WAI + path
    title = path.split('/')[-1]
    if re.fullmatch('/WAI/perspective-videos/[a-z0-9-]+/?', path):
        url = link.rstrip('/') + '/'
        page = _read(url)
        parser = _Tracks()
        parser.feed(page)
        _, src = _choose(parser.tracks, lang)
        link = urljoin(url, src)
        title = html.unescape(page.split('<title>', 1)[1].split('</title>', 1)[0].split('|')[0].strip())
    else:
        url = link
    p = _parts(link)
    if p.netloc != 'www.w3.org' or not re.fullmatch(r'/WAI/wai-videos/[\w/-]+(?:\.[\w-]+)*\.vtt', p.path):
        raise _CaptionError('仅支持 W3C WAI Perspectives 视频页及其公开 VTT 链接。')
    return title, url, _vtt(_read(_WAI + p.path)), 'W3C WAI · WebVTT'


def _bili(parts, lang):
    match = re.fullmatch(r'/video/(BV[A-Za-z0-9]{10})/?', parts.path)
    page = parse_qs(parts.query).get('p', ['1'])[0]
    if not match or not re.fullmatch('[1-9][0-9]{0,3}', page):
        raise _CaptionError('请粘贴含 BV 号的哔哩哔哩视频原链接。')
    bv = match[1]
    url = f'https://www.bilibili.com/video/{bv}/?p={page}'

    def api(endpoint, **params):
        payload = json.loads(_read('https://api.bilibili.com/x/' + endpoint + '?' +
                                   urlencode(dict(bvid=bv, **params))))
        if payload.get('code') != 0:
            raise _CaptionError(_NO_TRACK)
        return payload['data']

    video = api('web-interface/view')
    pages = video['pages']
    if int(page) > len(pages):
        raise _CaptionError('该分 P 不存在，请检查视频链接。')
    part = pages[int(page)-1]
    info = api('player/v2', cid=int(part['cid']))
    if info.get('need_login_subtitle') or (info.get('subtitle') or {}).get('need_login_subtitle'):
        raise _CaptionError(_NO_TRACK)
    tracks = [(t['lan'], t['subtitle_url']) for t in (info.get('subtitle') or {}).get('subtitles') or []
              if t.get('subtitle_url')]
    code, link = _choose(tracks, lang)
    if link.startswith('//'):
        link = 'https:' + link
    p = _parts(link)
    if p.netloc not in ('aisubtitle.hdslb.com', 'i0.hdslb.com', 'i1.hdslb.com', 'i2.hdslb.com',
                        'subtitle.bilibili.com') or not re.fullmatch(r'/bfs/subtitle/[\w/-]+\.json', p.path):
        raise _CaptionError('该字幕来源不受支持，请导入本地文件。')
    body = json.loads(_read(link))['body']
    cues = [_cue(t['from'], t['to'], t['content']) for t in body]
    title = video['title'] + (' · ' + part['part'] if len(pages) > 1 else '')
    return title, url, cues, '哔哩哔哩 · ' + code


def _youtube(parts, lang):
    if parts.netloc == 'youtu.be':
        vid = parts.path[1:]
    elif parts.path == '/watch':
        vid = parse_qs(parts.query).get('v', [''])[0]
    elif parts.path.startswith('/shorts/'):
        vid = parts.path[8:]
    else:
        vid = ''
    if not re.fullmatch('[a-zA-Z0-9_-]{11}', vid):
        raise _CaptionError('请粘贴单条 YouTube 视频链接。')
    url = _WATCH + vid
    page = _read(url)
    marker = re.search(r'\bytInitialPlayerResponse\s*=\s*', page)
    if not marker:
        raise _CaptionError(_NO_TRACK)
    video = json.JSONDecoder().raw_decode(page, marker.end())[0]
    if video.get('playabilityStatus', {}).get('status') != 'OK' or video['videoDetails']['videoId'] != vid:
        raise _CaptionError(_NO_TRACK)
    renderer = video.get('captions', {}).get('playerCaptionsTracklistRenderer', {})
    code, link = _choose([(t['languageCode'], t['baseUrl']) for t in renderer.get('captionTracks', [])], lang)
    p = _parts(link)
    if p.netloc != 'www.youtube.com' or p.path != '/api/timedtext' or parse_qs(p.query).get('v') != [vid]:
        raise _CaptionError('该字幕来源不受支持，请导入本地文件。')
    data = _read(link).strip()
    if not data:
        raise _CaptionError(_NO_TRACK)
    cues = []
    if data.startswith('WEBVTT'):
        cues = _vtt(data)
    elif data.startswith('{'):
        for event in json.loads(data)['events']:
            if event.get('segs'):
                start = event['tStartMs'] / 1000
                cues.append(_cue(start, start + event.get('dDurationMs', 0)/1000,
                                 ''.join(s['utf8'] for s in event['segs'])))
    else:
        root = ElementTree.fromstring(data)
        for line in root.iter():
            if line.tag in ('text', 'p'):
                start, duration = ((float(line.get('start')), float(line.get('dur', 0))) if line.tag == 'text'
                                   else (float(line.get('t'))/1000, float(line.get('d', 0))/1000))
                cues.append(_cue(start, start + duration, ''.join(line.itertext())))
    return video['videoDetails']['title'], url, cues, 'YouTube · ' + code


def fetch(url, lang='zh'):
    """Fetch one public video. Cue offsets use seconds; URL never includes session tokens."""
    try:
        p = _parts(url.strip() if isinstance(url, str) else '')
        lang = str(lang).lower()
        if p.netloc in ('www.bilibili.com', 'bilibili.com', 'm.bilibili.com'):
            result = _bili(p, lang)
        elif p.netloc in ('www.youtube.com', 'youtube.com', 'm.youtube.com', 'youtu.be'):
            result = _youtube(p, lang)
        elif p.netloc == 'www.w3.org':
            result = _wai(url.strip(), lang)
        else:
            raise _CaptionError('支持哔哩哔哩 BV、YouTube 单条视频及 W3C WAI 公开字幕。')
        title, url, cues, source = result
        cues = sorted((c for c in cues if c['text']), key=lambda c: c['start'])
        if not cues:
            raise _CaptionError(_NO_TRACK)
        if len(cues) > 50000:
            raise _CaptionError('字幕超过 5 万句，请分段导入。')
        return dict(title=title[:240], url=url, cues=cues, source=source)
    except _CaptionError:
        raise
    except requests.RequestException:
        raise _CaptionError('视频站点连接失败，请检查网络或导入已有字幕。') from None
    except (ParseError, DefusedXmlException, KeyError, TypeError, AttributeError,
            IndexError, OverflowError, RecursionError, ValueError):
        raise _CaptionError('公开字幕格式无法读取，请导入已有字幕。') from None
