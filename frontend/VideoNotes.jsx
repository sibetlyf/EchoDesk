import React,{useRef,useState,useEffect} from 'react'
import {Clapperboard,BookOpen,Search,Users,Plus,Pin,Trash2,Network,ArrowUpRight,Download,NotebookPen,ChevronRight,Sparkles,FileText} from 'lucide-react'
import {Markdown} from './Desk'
import './video.css'

const time=t=>[Math.floor(t/3600),Math.floor(t/60)%60,Math.floor(t)%60].map(n=>String(n).padStart(2,'0')).join(':').replace(/^00:/,'')
const cues=['回声 EchoDesk · 让会议留下可核对的记录','从首页打开会议检测，设置自动触发规则。','按说话人查看实时发言，核对文字与时间。','从会议中打开共享文档，直接定位引用原文。','跟进任务进度，在首页日历查看安排。','按团队模板生成表格纪要。','在工作台更新任务，查看完成状态。','回声 EchoDesk'].map((text,i)=>({text,start:[0,4,9,15,21,27,33,37][i]}))
const demo={title:'从一次会议到一份可追踪的笔记',source:'回声宣传片 · 人工画面注释',cues,id:'demo',digest:{highlights:[2,3,5].map(index=>({index,text:cues[index].text})),decisions:[],chapters:['检测与记录','文档与任务','纪要与跟进'].map((title,i)=>({title,index:i?i*2+1:0,points:[i*2+1,i*2+2].map(index=>({index,text:cues[index].text}))}))}}
const tabs=[['字幕',FileText],['摘要',Sparkles],['检索',Search],['人物',Users],['导图',Network]]
const media='video/*,audio/*'
const sources='https://www.w3.org/WAI/perspective-videos/captions/'
function download(name,body){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([body],{type:'text/plain;charset=utf-8'}))
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}

export default function VideoNotes({state,api,openSaved}){
 const [list,L]=useState([]),[doc,D]=useState(demo),[tab,T]=useState(1),[status,S]=useState(''),[busy,B]=useState(false)
 const [query,Q]=useState(''),[selected,C]=useState([]),[who,W]=useState(''),[page,P]=useState(0),[active,A]=useState(0)
 const [url,U]=useState(''),[raw,R]=useState(''),[title,H]=useState(''),[file,F]=useState(null),[src,V]=useState('')
 const [target,N]=useState(''),[tags,G]=useState(''),[question,J]=useState(''),[answer,Y]=useState(''),[draft,E]=useState('')
 const player=useRef(),dialog=useRef(),search=useRef(),lang=useRef()
 const call=(action,id)=>api('video',{action,id})
 const [jobs,setJobs]=useState([]),[parts,setParts]=useState([]),[accounts,setAccounts]=useState({}),[windows,useWindows]=useState(true)
 const sites=['哔哩哔哩','抖音','小红书']
 const request=(action,opts={})=>api('video/import',{action,...opts})
 const pending=jobs.some(j=>!j.done)
 const refresh=async()=>{const a={};for(const site of sites)a[site]=await request('status',{site});setAccounts(a)}
 const browse=(site)=>run(async()=>{
  await request(accounts[site]?.open?'close':'login',{site});await refresh()
  S('请在独立窗口完成登录，关闭后结束会话。')
 })
 useEffect(()=>{
  let closed=false,timer
  async function poll(){
   try{
    const batch=await request('jobs')
    if(closed)return
    setJobs(batch)
    if(batch.some(x=>x.video))L(await call('list'))
    if(!closed&&batch.some(j=>!j.done))timer=setTimeout(poll,1100)
   }catch(e){if(!closed)S(e.message)}
  }
  poll();return()=>{closed=true;clearTimeout(timer)}
 },[pending,jobs.length])
 const enqueue=only=>run(async()=>{
  const urls=parts.length?parts.filter(x=>x.checked).map(x=>x.url):url.trim().split(/\n+/)
  const batch=await request('start',{urls,only,lang:lang.current.value,session:windows})
  setJobs(batch);setParts([]);U('');S('可以关闭导入面板，任务将继续处理。')
 })
 const queue=jobs.length>0&&<div className="vqueue"><div className="vbar"><b>导入记录 · {jobs.filter(j=>j.video).length} / {jobs.length}</b>
 <button onClick={()=>run(async()=>setJobs(await request(pending?'cancel':'clear')))}>{pending?'停止队列':'清空记录'}</button></div>
 {jobs.map(j=><div key={j.id}><span>{j.title||j.label}<small>{j.error||j.source||j.stage} {j.total>0?time(j.at)+' / '+time(j.total):j.video?' · '+j.count+' 句 · '+j.chapters+' 节':''}</small></span>
 {j.video&&<button onClick={()=>run(async()=>{reset(await call('read',j.video));dialog.current.close()})}>打开</button>}</div>)}</div>
 async function run(fn){
  if(busy)return
  B(true);S('')
  try{await fn()}catch(e){S(e.message||String(e))}finally{B(false)}
 }
 function reset(next,video){
  D(next);T(1);A(0);C([]);P(0);Q('');W('');Y('');E('');J('');G('');N('')
  sessionStorage.echoReading=next.id
  V(video?URL.createObjectURL(video):'')
 }
 useEffect(()=>()=>{if(src)URL.revokeObjectURL(src)},[src])
 useEffect(()=>{
  run(async()=>{const items=await call('list');L(items)
   const id=sessionStorage.echoReading
   if(items.some(x=>x.id===id)){
    const media=await call('read',id);reset(media)
    if(sessionStorage.echoAt){
     const at=Number(sessionStorage.echoAt);delete sessionStorage.echoAt
     const i=Math.max(0,media.cues.findLastIndex(c=>Math.floor(c.start)<=at))
     T(0);A(i);P(Math.floor(i/60));requestAnimationFrame(()=>document.getElementById('cue-'+i)?.scrollIntoView({block:'center'}))
    }
   }
  })
  const focus=e=>{if(e.key==='/'&&!['TEXTAREA','INPUT','SELECT'].includes(e.target.tagName)&&!dialog.current?.open){
   e.preventDefault();T(2);requestAnimationFrame(()=>search.current?.focus())}}
  document.addEventListener('keydown',focus);return()=>document.removeEventListener('keydown',focus)
 },[])
 const {digest,cues:rows,id}=doc
 const local=id==='demo'?'/promo/EchoDesk-Promo.mp4':src
 const speakers=[...new Set(rows.map(x=>x.speaker).filter(Boolean))]
 const indices=rows.map((_,i)=>i)
 const matches=indices.filter(i=>tab===2?rows[i].text.toLowerCase().includes(query.trim().replace(/^"|"$/g,'').toLowerCase()):tab!==3||!who||rows[i].speaker===who)
 const chosen=new Set(selected)
 const pick=i=>C(old=>old.includes(i)?old.filter(n=>n!==i):[...old,i])
 const jump=i=>{
  Q('');W('');T(0);A(i);P(Math.floor(i/60))
  if(player.current)player.current.currentTime=rows[i].start
  requestAnimationFrame(()=>document.getElementById('cue-'+i)?.scrollIntoView({block:'nearest'}))
 }
 const format=i=>'['+time(rows[i].start)+'] '+(rows[i].speaker?rows[i].speaker+' · ':'')+rows[i].text
 const excerpt=selected.length?[...selected].sort((a,b)=>a-b):(tab===1||tab===4)?[...new Set([...digest.decisions,...digest.highlights].map(x=>x.index))]:matches
 const text=excerpt.map(format).join('\n\n')
 const note=['## '+doc.title,doc.source+' '+(doc.url||'')+'\n\n回声来源 · '+id,tags.split(/[\s,，#]+/).filter(Boolean).map(t=>'#'+t).join(' '),text,draft].filter(Boolean).join('\n\n')
 const old=state.notes.find(x=>String(x.id)===target)
 function save(){
  run(async()=>{
   if(target&&!old)throw Error('原笔记已删除，请重新选择')
   const saved=await api('notes',old?{...old,body:old.body+'\n\n'+note}:{title:doc.title,body:note})
   await openSaved(saved)
  })
 }
 function ask(q){
  run(async()=>{
   if(!text||text.length>12000)throw Error('请勾选 1 至 12000 字的字幕或重点')
   const r=await api('video/ask',{text,question:q});Y(r.answer)
  })
 }
 async function transcribe(){
  if(file.size>200*1024*1024)throw Error('本地转写支持 200 MB 以内的文件，较大的视频请配套字幕')
  S('正在读取音轨…')
  const ctx=new AudioContext({sampleRate:16000})
  let audio
  try{audio=await ctx.decodeAudioData(await file.arrayBuffer())}catch{throw Error('音轨不可读，请改用 WAV 或导入字幕')}finally{await ctx.close()}
  const result=[]
  for(let pos=0;pos<audio.length;pos+=16000*120){
   S('本地转写 '+time(pos/16000)+' / '+time(audio.duration))
   const pcm=new Float32Array(Math.min(16000*120,audio.length-pos))
   for(let n=0;n<audio.numberOfChannels;n++){
    const channel=audio.getChannelData(n)
    for(let i=0;i<pcm.length;i++)pcm[i]+=channel[i+pos]/audio.numberOfChannels
   }
   const body=new FormData();body.append('pcm',new Blob([pcm]))
   for(const cue of await api('video/audio',body))result.push({...cue,start:cue.start+pos/16000,end:cue.end+pos/16000})
  }
  if(!result.length)throw Error('没有识别到语音，请检查录音或选择字幕')
  return result
 }
 function submit(){
  run(async()=>{
   const data={action:'import',title:title||file?.name,url:url.trim(),lang:lang.current.value,raw}
   if(!data.url&&!raw.trim()){data.raw='';data.cues=await transcribe()}
   S('正在读取字幕并整理重点…')
   const next=await api('video',data)
   reset(next,data.url?null:file);dialog.current.querySelectorAll('input[type=file]').forEach(el=>el.value='');L(await call('list'));S('');U('');R('');H('');F(null);dialog.current.close()
  })
 }
 function point(p){
  return <div className="vpoint" key={p.index}><input aria-label={'摘录 '+time(rows[p.index].start)} type="checkbox" checked={chosen.has(p.index)} onChange={()=>pick(p.index)}/><button onClick={()=>jump(p.index)}>{time(rows[p.index].start)}</button><span>{p.text}</span></div>
 }
 const chapter=digest.chapters.filter(x=>x.index<=active).at(-1)
 return <div className="videoNotes">
 <div className="vbar"><Clapperboard size={20}/><strong>视频笔记</strong>
 {id!=='demo'&&<button disabled={busy} onClick={()=>run(async()=>{S('正在生成摘要、章节与导图…');const digest=await api('chapters',{kind:'video',id,generate:true});D({...doc,digest});S('已保存，点击时间可核对原文')})}>模型整理</button>}
 <select aria-label="视频库" value={id} disabled={busy} onChange={e=>{const key=e.target.value;run(async()=>reset(key==='demo'?demo:await call('read',key)))}}>
 <option value="demo">示例 · 回声宣传片</option>{list.map(x=><option key={x.id} value={x.id}>{x.pinned?'★ ':''}{x.title}</option>)}</select>
 {id!=='demo'&&<><button title="置顶或取消置顶" onClick={()=>run(async()=>L(await call('pin',id)))}><Pin size={15} fill={list.find(x=>x.id===id)?.pinned?'currentColor':'none'}/></button>
 <button title="删除视频笔记" onClick={()=>confirm('删除这份字幕和摘要？已摘录到私人笔记的内容会保留。')&&run(async()=>{L(await call('delete',id));reset(demo)})}><Trash2 size={15}/></button></>}
 <button className="primary" disabled={busy} onClick={()=>{S('');dialog.current.showModal();refresh().catch(e=>S(e.message))}}><Plus size={16}/> 导入视频</button>{pending&&<small>后台处理中</small>}</div>
 <div className="vcols"><div><small>{doc.source}　/　{rows.length} 条记录</small><h1>{doc.title}</h1>
 <div className="vtabs">{tabs.map(([label,Icon],i)=><button key={i} aria-pressed={tab===i} onClick={()=>{T(i);P(0);if(i===2)requestAnimationFrame(()=>search.current?.focus())}}><Icon size={17}/>{label}<small>{[rows.length,digest.highlights.length,'/',speakers.length,digest.chapters.length][i]}</small></button>)}</div>
 <div className="vpanel">
  {tab===4?<section className="branchMap"><div className="row"><button onClick={e=>e.currentTarget.closest('section').classList.toggle('fullMap30')}>放大 / 还原</button>{[true,false].map(open=><button key={String(open)} onClick={e=>e.currentTarget.closest('section').querySelectorAll('details').forEach(d=>d.open=open)}>{open?'全部展开':'全部折叠'}</button>)}</div><strong>{doc.title}</strong>
 {digest.chapters.map((c,i)=><details key={i} open={i===0}><summary>{time(rows[c.index].start)}　{c.title}</summary>
 <button onClick={()=>C([...new Set([...selected,...c.points.map(x=>x.index)])])}>摘录分支</button>{c.points.map(point)}</details>)}</section>:tab===1?<>{digest.model&&<p>{digest.overview}</p>}<h3>核心要点 <small>{digest.model?'模型整理':'本地摘录'} · 点击时间核对</small></h3>{digest.highlights.length?digest.highlights.map(point):<p>暂无可提取的要点，请查看字幕。</p>}
 {!!digest.decisions.length&&<><h3>决策原句 · 请核对</h3>{digest.decisions.map(point)}</>}
 <h3>分段笔记</h3>{digest.chapters.map((c,i)=><details key={id+i} open={i===0}><summary><ChevronRight size={15}/> {time(rows[c.index].start)}　{c.title}</summary>
 <button onClick={()=>C([...new Set([...selected,...c.points.map(x=>x.index)])])}>摘录本节要点</button>{c.points.map(point)}</details>)}</>:<>
 {tab===2&&<input ref={search} placeholder="检索当前视频，支持双引号短语" value={query} onChange={e=>{Q(e.target.value);P(0)}}/>}
 {tab===3&&(speakers.length?<select aria-label="说话人" value={who} onChange={e=>{W(e.target.value);P(0)}}><option value="">全部说话人</option>{speakers.map(s=><option key={s}>{s}</option>)}</select>:<p>字幕没有人物标签，无法仅凭文字确认身份。</p>)}
 <div className="vbar"><small>{matches.length} 句 · 第 {page+1} 页</small><button disabled={!page} onClick={()=>P(page-1)}>上一页</button><button disabled={matches.length<=(page+1)*60} onClick={()=>P(page+1)}>下一页</button></div>
 {matches.slice(page*60,page*60+60).map(i=><div key={i} id={'cue-'+i} className={'vpoint '+(active===i?'vactive':'')}><input type="checkbox" aria-label={'摘录 '+time(rows[i].start)} checked={chosen.has(i)} onChange={()=>pick(i)}/><button onClick={()=>jump(i)}>{time(rows[i].start)}</button><span>{rows[i].speaker&&<b>{rows[i].speaker}　</b>}{rows[i].text}</span></div>)}</>}
 </div></div>

 <div className="vside">
 {local?<video key={local} ref={player} src={local} controls preload="metadata" poster={id==='demo'?'/promo/EchoDesk-Poster.jpg':undefined} onTimeUpdate={e=>{const t=e.target.currentTime;A(Math.max(0,rows.findLastIndex(r=>r.start<=t)))}}/>:null}
 {doc.url&&/^https:\/\//.test(doc.url)&&<a href={doc.url} target="_blank" rel="noreferrer">打开原网页 <ArrowUpRight size={14}/></a>}
 {id!=='demo'&&<label className="vfile">{src?'更换媒体':'关联本地视频或音频以跟读'}<input type="file" accept={media} onChange={e=>{if(e.target.files[0])V(URL.createObjectURL(e.target.files[0]))}}/></label>}
 <div className="vpanel"><h3><BookOpen size={16}/> 章节 <small>{digest.chapters.length}</small></h3>
 <div className="vchap">{digest.chapters.map(c=><button key={c.index} className={chapter===c?'vactive':''} onClick={()=>jump(c.index)}><span>{c.title}</span>{time(rows[c.index].start)}</button>)}</div></div>
 <div className="vpanel"><h3><NotebookPen size={16}/> 摘录到笔记 <small>{selected.length?'已选 '+selected.length+' 句':'当前视图 · '+excerpt.length+' 句'}</small></h3>
 {selected.length>0&&<button onClick={()=>C([])}>清空选择</button>}
 <textarea placeholder="写下想法，和原文一起保存…" value={draft} onChange={e=>E(e.target.value)}/>
 <input value={tags} placeholder="标签，用空格分隔" onChange={e=>G(e.target.value)}/>
 <select aria-label="目标笔记" value={target} onChange={e=>N(e.target.value)}><option value="">新建私人笔记</option>{state.notes.map(n=><option key={n.id} value={n.id}>追加 · {n.title}</option>)}</select>
 <div className="vbar"><button disabled={!text||busy} className="primary" onClick={save}>保存并打开</button><button disabled={!text||busy} onClick={()=>run(async()=>{await api('workspace',{action:'capture',kind:'视频',tag:doc.title,body:note});S('已摘入笔记收件箱')})}>摘入收件箱</button>
 <button title="导出 Markdown" onClick={()=>download(doc.title+'.md',note)}><Download size={14}/> MD</button><button onClick={()=>download(doc.title+'.txt',text)}>TXT</button></div>
 <details><summary><Sparkles size={15}/> 询问 AI · 翻译与整理</summary>
 <small>使用已配置的语言模型处理当前摘录</small>
 <input placeholder="这段有哪些未解决的问题？" value={question} onChange={e=>J(e.target.value)}/>
 <div className="vbar"><button disabled={busy} onClick={()=>ask(question||'按主题整理要点、决定和待确认项')}>{question?'提问':'整理'}</button><button disabled={busy} onClick={()=>ask('逐句翻译为简体中文')}>译为中文</button></div>
 {answer&&<><Markdown text={answer}/><button onClick={()=>{E(draft+'\n\n'+answer);Y('')}}>加入笔记草稿</button></>}</details>
 </div></div></div>
 {!dialog.current?.open&&(status||busy)&&<div className="vmsg" role="status">{status||'处理中…'}</div>}
 <dialog ref={dialog} onCancel={e=>{if(busy)e.preventDefault()}}><h2>导入视频</h2>
 <p>粘贴公开链接，或选择本地媒体与字幕。仅保存字幕和摘要，重新打开时可再次关联媒体。</p>
 <div className="vbar">{sites.map(site=><button key={site} onClick={()=>browse(site)}>{site} · {accounts[site]?.open?'关闭窗口':'登录'}</button>)}</div>
 <label><input type="checkbox" checked={windows} onChange={e=>useWindows(e.target.checked)}/> 优先使用已打开的平台窗口</label>
 {accounts['小红书']?.loginPrompt&&<small>小红书页面提示登录，请确认后复制能播放的完整网址。</small>}
 <textarea aria-label="视频链接" rows="2" placeholder="粘贴 BV 号、抖音、小红书或其他支持的链接，每行一个" value={url} onChange={e=>{U(e.target.value);setParts([])}}/>
 {url.trim()&&<div className="vbar"><button disabled={busy} onClick={()=>run(async()=>setParts((await request('parts',{url})).map((v,i)=>({...v,checked:!i}))))}>选择分 P</button>
 {!!parts.length&&<button onClick={()=>setParts(parts.map(x=>({...x,checked:!parts.every(v=>v.checked)})))}>全选 / 取消</button>}</div>}
 {!!parts.length&&<div className="vqueue">{parts.map((x,i)=><label key={i}><input type="checkbox" checked={x.checked} onChange={()=>setParts(parts.map(v=>v===x?{...v,checked:!v.checked}:v))}/> P{i+1}　{x.label}</label>)}</div>}
 {queue}
 <div className="vbar"><button onClick={()=>{U(sources);setParts([])}}>试用公开样本</button><select ref={lang} aria-label="优先字幕语言"><option value="zh">中文优先</option><option value="en">英语优先</option></select></div>
 {!url.trim()&&<><input value={title} placeholder="标题（可选）" onChange={e=>H(e.target.value)}/>
 <label className="vfile">{file?.name||'选择本地视频或音频'}<input type="file" accept={media} onChange={e=>F(e.target.files[0])}/></label>
 <label className="vfile">选择 SRT / VTT / BCC / JSON / LRC<input type="file" accept=".vtt,.srt,.bcc,.json,.lrc,.txt" onChange={e=>{const f=e.target.files[0];if(f)run(async()=>{if(f.size>14000000)throw Error('请拆分字幕文件');R(await f.text());if(!title)H(f.name.replace(/\.[^.]+$/,''))})}}/></label>
 <textarea value={raw} placeholder="或粘贴带时间码的字幕，例如 00:03 今天讨论交付计划" onChange={e=>R(e.target.value)}/></>}
 <p role="status">{status||'没有字幕时，使用已安装的本地模型转写媒体音轨。'}</p>
 <div className="vbar"><button disabled={busy} onClick={()=>{S('');dialog.current.close()}}>取消</button>{url.trim()&&<button disabled={busy} onClick={()=>enqueue(true)}>获取公开字幕</button>}<button className="primary" disabled={busy||(!url.trim()&&!raw.trim()&&!file)} onClick={url.trim()?()=>enqueue(false):submit}>{url.trim()?'自动导入':raw.trim()?'整理字幕':'本地转写'}</button></div></dialog>
 </div>
}
