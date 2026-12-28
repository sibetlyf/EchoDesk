import fs from 'node:fs'
import {marked} from 'marked'
const read=name=>fs.readFileSync(name,'utf8').replace(/^\uFEFF/,'')
const source=read('UserGuide.md')
const parts=marked.parse(source).split('<h2>').slice(1)
const sections=parts.map((part,i)=>{
 const [title,content]=part.split('</h2>')
 const body=content.replace(/<img src="(docs\/[a-z]+\d+\.png)" alt="([^"]*)">/g,(_,file,alt)=>
   '<figure><img loading="lazy" alt="'+alt+'" src="data:image/png;base64,'+fs.readFileSync(file).toString('base64')+'"><figcaption>'+alt+'</figcaption></figure>')
 return {title,body,id:'ch'+(i+1),index:String(i+1).padStart(2,'0')}
})
if(sections.length!==11||sections.some(x=>/<img [^>]*src="(?!data:)/.test(x.body)))throw Error('Guide structure or image path')
const tpl=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>回声 EchoDesk · 操作手册</title><style>${read('docs/guide.css')}</style>
<body><aside><a class="brand" href="#ch1"><span aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span> 回声 <b>EchoDesk</b></a>
<div class="tools"><input type=search id=find aria-label="搜索操作手册" placeholder="搜索手册，例如声纹" autocomplete="off"><span id=result role=status></span></div>
<nav aria-label="手册目录">${sections.map(s=>`<a href="#${s.id}"><small>${s.index}</small>${s.title}</a>`).join('')}</nav>
<div class=actions><button id=mode>切换配色</button><button id=print>打印手册</button></div></aside>
<main><header><small>ECHODESK　/　WINDOWS X64　 ·　1.13.0</small><h1>操作手册</h1><p>从第一次模拟记录，到把会议里的决定带到下一次跟进。</p></header>
<p id=empty hidden>没有匹配的章节。可以试试“入会”“纪要”或“模型”。</p>
${sections.map(s=>`<section id="${s.id}"><h2><small>${s.index}</small>${s.title}</h2>${s.body}</section>`).join('')}
<footer>回声 EchoDesk　 ·　1.13.0 本机评估版　 ·　 <a href="#ch1">返回开头 ↑</a></footer></main>`
for(const dir of ['build','release'])fs.mkdirSync(dir,{recursive:true})
fs.writeFileSync('build/guide.html',tpl+'<script src="/guide.js"></script></body></html>')
fs.writeFileSync('release/UserGuide.html',tpl+'<script>'+read('docs/guide.js')+'</script></body></html>')
