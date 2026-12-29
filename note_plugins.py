"""NoteGen desktop ZIP reader. Verified catalog. No extraction or native host execution."""
import hashlib,io,json,re,zipfile

RENDERERS=frozenset("top.notegen."+name for name in (
    "markmap","graphviz","vega","wavedrom","nomnoml","abc","dbml","echarts","bpmn","plantuml","d2","excalidraw"))



import time,base64,requests,threading
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

ROOT='https://download.notegen.top/plugins/v1/'
KEY='ifAHDMAOK6PLW8k5nG7SvXQlPh7czT3wS6rCAtV5N98='
_cache=None
_guard=threading.Lock()

def fetch(url,limit):
    try:
        with requests.get(url,timeout=(5,15),stream=True,allow_redirects=False) as r:
            if r.status_code!=200:raise ValueError('插件源不可用，请稍后重试')
            buf=bytearray()
            for block in r.iter_content(32768):
                buf.extend(block)
                if len(buf)>limit:raise ValueError('插件源数据过大')
            return bytes(buf)
    except requests.RequestException:raise ValueError('连接 NoteGen 市场失败，可导入本地包') from None

def catalog(refresh=False):
    global _cache
    with _guard:
        if not refresh and _cache and time.time()<_cache[0]:return _cache[1]
        data=fetch(ROOT+'index.json',4000000)
        signature=fetch(ROOT+'index.sig',8192)
        try:
            Ed25519PublicKey.from_public_bytes(base64.b64decode(KEY)).verify(base64.b64decode(signature.strip(),validate=True),data)
        except (InvalidSignature,ValueError):raise ValueError('NoteGen 目录签名不符，已停止加载') from None
        index=json.loads(data)
        if index['schemaVersion']!=1 or index['expiresAt']<=time.time()*1000:raise ValueError('目录已过期或版本不支持')
        result=[]
        for item in index['plugins']:
            release=next((r for r in item['releases'] if 'desktop' in r['platforms']),None)
            if not release:continue
            loc=item.get('localizations',{}).get('zh-CN') or item
            url=next((x for x in release['packageUrls'] if x.startswith(ROOT+'packages/')),None)
            perms=release['permissions']
            result.append(dict(id=item['id'],version=release['version'],name=loc['name'],description=loc['description'],
               permissions=list(perms),compatible=bool(url and ((set(perms)=={'editor.read'} and item['id']=='top.notegen.editor-statistics') or (not perms and item['id'] in RENDERERS|{'top.notegen.themes'}))),
               url=url,digest=release['packageSha256']))
        _cache=(min(time.time()+900,index['expiresAt']/1000),result)
        return result

def market_install(key,digest):
    item=next((x for x in catalog() if x['id']==key and x['compatible'] and x['digest']==digest),None)
    if not item:raise ValueError('目录已变化或插件不兼容，请刷新')
    raw=fetch(item['url'],3000000)
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('安装包与签名目录不符')
    pkg=unpack(raw,market=True)
    if pkg['id']!=key or pkg['version']!=item['version']:raise ValueError('插件标识或版本与目录不符')
    return pkg

def unpack(raw,market=False):
    if not 0<len(raw)<=3000000:raise ValueError('请选择 3 MB 以内的插件包')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files=z.infolist()
        if len(files)>100 or sum(x.file_size for x in files)>6000000 or len(set(z.namelist()))!=len(files):
            raise ValueError('插件体积或文件列表异常')
        index=json.loads(z.read('integrity.json'))
        entries=index['files']
        if index['algorithm']!='sha256' or len(entries)>100:raise ValueError('不支持的完整性清单')
        verified={}
        for item in entries:
            name=item['path']
            if name in verified or not re.fullmatch(r'[\w./-]+',name) or '..' in name:raise ValueError('插件路径无效')
            content=z.read(name)
            if item['size']!=len(content) or item['sha256']!=hashlib.sha256(content).hexdigest():
                raise ValueError('插件内容与清单不符')
            verified[name]=content
        p=json.loads(verified['plugin.json'])
        if (p['manifestVersion']!=1 or 'desktop' not in p['platforms'] or
            not re.fullmatch(r'[\w.-]{2,100}',p['id'])):raise ValueError('需要 NoteGen 桌面插件 v1')
        perms=p.get('permissions',{})
        if not perms and market and p['id'] in RENDERERS and not p.get('entry'):
            renderer,=p['resources']['codeBlockRenderers']
            assets=renderer['assets']
            lang=renderer['languages']
            if not lang or not all(re.fullmatch('[a-zA-Z0-9_-]{1,50}',x) for x in lang):
                raise ValueError('图表语言无效')
            loc=json.loads(verified.get('locales/zh-CN.json',b'{}'))
            def caption(v):return str(loc.get(v.strip('%'),v))[:150]
            return dict(id=p['id'],name=caption(p['name']),description=caption(p.get('description','')),
                        version=str(p['version']),commands=[],fields=[],languages=lang,locale={},
                        script=verified[renderer['script']].decode('utf8'),
                        assets={a:base64.b64encode(verified[a]).decode() for a in assets},
                        digest=hashlib.sha256(raw).hexdigest())
        if not perms and p.get('resources',{}).get('themes') and not p.get('entry'):
            loc=json.loads(verified.get('locales/zh-CN.json',b'{}'))
            def name(x):return str(loc.get(x.strip('%'),x))[:100]
            themes=[]
            for t in p['resources']['themes'][:80]:
                item=dict(name=name(t['name']))
                for mode in ('light','dark'):
                    palette={}
                    for k in ['background','foreground','card','primary','secondary','mutedForeground','border']:
                        h,s,l=t[mode][k]
                        if not all(type(v) in (int,float) for v in (h,s,l)) or not (0<=h<=360 and 0<=s<=100 and 0<=l<=100):raise ValueError('主题颜色无效')
                        palette[k]=f'hsl({h} {s}% {l}%)'
                    item[mode]=palette
                themes.append(item)
            return dict(id=p['id'],name=name(p['name']),version=str(p['version']),description=name(p.get('description','')),
                commands=[],fields=[],themes=themes,locale={},script='',digest=hashlib.sha256(raw).hexdigest())
        if set(perms)!={'editor.read'} or perms['editor.read'].get('scope')!='active-editor':
            raise ValueError('仅兼容当前文稿只读插件，不支持额外权限')
        loc=json.loads(verified.get('locales/zh-CN.json',b'{}'))
        def tr(v):return str(loc.get(v.strip('%'),v))[:150]
        commands=[dict(id=x['id'],title=tr(x['title'])) for x in p['contributes']['commands']]
        if not commands or len(commands)>60 or any(not isinstance(x['id'],str) for x in commands):raise ValueError('缺少可执行命令')
        fields=[dict(key=x['key'],title=tr(x['title']),value=bool(x.get('default'))) for x in p['contributes'].get('settings',[]) if x.get('type')=='boolean']
        return dict(id=p['id'],name=tr(p['name']),version=str(p['version']),description=tr(p.get('description','')),
                    commands=commands,fields=fields,locale=loc,script=verified[p['entry']].decode('utf8'),digest=hashlib.sha256(raw).hexdigest())


def handle(c,request):
    c.execute("create table if not exists note_plugins(id text primary key,package text,enabled integer default 0,settings text default '{}')")
    if request.mimetype=='multipart/form-data':
        try:pkg=unpack(request.files['file'].read(3000001))
        except (KeyError,IndexError,TypeError,AttributeError,zipfile.BadZipFile,UnicodeError,RuntimeError,json.JSONDecodeError):
            raise ValueError('无法读取 NoteGen 插件或完整性清单') from None
        c.execute("insert or replace into note_plugins(id,package) values(?,?)",(pkg['id'],json.dumps(pkg)))
    else:
        d=request.json
        op,key=d.get('op'),d.get('id')
        if op=='render':
            row=c.execute('select package from note_plugins where id=? and enabled=1',(key,)).fetchone()
            if not row or key not in RENDERERS:raise ValueError('请先启用图表插件')
            pkg=json.loads(row[0])
            if d.get('language') not in pkg.get('languages',[]):raise ValueError('图表格式不支持')
            return dict(script=pkg['script'],assets=pkg['assets'])
        if op=='market':return catalog(bool(d.get('refresh')))
        if op=='install':
            pkg=market_install(key,d.get('digest'))
            c.execute("insert or replace into note_plugins(id,package) values(?,?)",(key,json.dumps(pkg)))
        if op=='delete':c.execute('delete from note_plugins where id=?',(key,))
        if op=='enable':c.execute('update note_plugins set enabled=? where id=?',(int(d.get('value') is True),key))
        if op=='settings' and isinstance(d.get('fields'),dict):
            c.execute('update note_plugins set settings=? where id=?',(json.dumps({k:v for k,v in d['fields'].items() if type(v) is bool}),key))
        if op=='run':
            r=c.execute('select * from note_plugins where id=? and enabled=1',(key,)).fetchone()
            if not r:raise ValueError('请启用插件并授权只读访问')
            p=json.loads(r['package'])
            if d.get('digest')!=p['digest']:raise ValueError('插件已变更，请重新打开')
            return p
    result=[]
    for row in c.execute('select * from note_plugins order by id'):
        p=json.loads(row['package'])
        del p['script'],p['locale']
        p.pop('assets',None)
        result.append(dict(p,enabled=bool(row['enabled']),prefs=json.loads(row['settings'])))
    return result
