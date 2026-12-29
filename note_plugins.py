"""NoteGen desktop ZIP reader. No extraction, network, subprocess or native plugin execution."""
import hashlib,io,json,re,zipfile


def unpack(raw):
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
        result.append(dict(p,enabled=bool(row['enabled']),prefs=json.loads(row['settings'])))
    return result
