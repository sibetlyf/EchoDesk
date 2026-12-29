import React,{useEffect,useLayoutEffect,useRef,useState} from 'react'
import Welcome from './Welcome'
import {GridStack} from 'gridstack'
import 'gridstack/dist/gridstack.min.css'
import {gsap} from 'gsap'
import {CalendarDays,CalendarPlus,Video,Mic,Plus,Check,ArrowUpRight,Grip,ChevronDown,ChevronRight,X,AudioLines,Upload,SlidersHorizontal,NotebookPen,Workflow,Search,Quote,Sparkles,ListChecks,NotebookText,PanelsTopLeft,Undo2,Square,SquareCheck,Radio,Scaling,ArrowRight,SquarePen,Settings2} from 'lucide-react'
import {marked} from 'marked'
import DOMPurify from 'dompurify'

const widgets={
 agenda:['今日日程',CalendarDays,'日历、预约与快速入会'],
 tasks:['任务进度',ListChecks,'会议中的工作任务'],
 canvas:['智能画布',Workflow,'根据会议原话整理信息'],
 agent:['会议 Agent',Sparkles,'整理、历史召回和归档'],
 voice:['语音与声纹',Mic,'录制样本与声音匹配'],
 clips:['发言收藏',Quote,'查看标记的逐字稿'],
 topics:['跨会检索',Search,'从历史会议找到原话'],
 monitor:['检测中心',Radio,'查看运行中的会议与触发规则'],
 pad:['快速笔记',SquarePen,'在首页起草，保存到笔记库']
}
const defaults=['agenda','tasks','canvas']
const colFor=w=>w>=955?12:w>=620?8:4
const empty=()=>({order:defaults,hidden:[],pinned:[],fold:[],layouts:{}})
const read=()=>{try{let data=JSON.parse(localStorage.getItem('echo.desk.11'));if(data&&data.layouts&&Array.isArray(data.order))return data}catch{}return empty()}
const date=d=>[d.getFullYear(),d.getMonth()+1,d.getDate()].map(v=>String(v).padStart(2,'0')).join('-')
const button=(a,l,Icon,id='',cls='')=><button data-action={a} data-id={id} className={cls}>{Icon&&<Icon/>}{l}</button>
const run=(id,name,Icon,fn)=><button title={name} aria-label={name} key={id} onClick={fn}><Icon/></button>
const escMD=s=>DOMPurify.sanitize(marked.parse(s||'',{breaks:true}),{ALLOWED_TAGS:['table','thead','tbody','tr','th','td','p','ul','li','ol','strong','del','em','h1','h2','h3','h4','h5','h6','code','pre','blockquote','br'],ALLOWED_ATTR:[]})
// Only meeting reports have an active transcript. Keep exported Markdown intact.
function reportHTML(text){
 const template=document.createElement('template')
 template.innerHTML=escMD(text)
 const walker=document.createTreeWalker(template.content,NodeFilter.SHOW_TEXT)
 const nodes=[]
 while(walker.nextNode())nodes.push(walker.currentNode)
 for(const node of nodes){
  if(node.parentElement?.closest('code,pre'))continue
  const value=node.textContent
  let cursor=0
  const fragment=document.createDocumentFragment()
  for(const match of value.matchAll(/\[\d{1,12}\](?:[ \t]*\[\d{1,12}\])*/g)){
   fragment.append(value.slice(cursor,match.index))
   const ids=match[0].match(/\d+/g)
   const refs=document.createElement('span')
   refs.className='claimRefs'
   for(const id of ids){
    const link=document.createElement('button')
    link.type='button'
    link.dataset.action='locate'
    link.dataset.id=id
    link.textContent='['+id+']'
    link.title='定位到发言 '+id
    refs.append(link)
   }
   if(ids.length>2){
    const group=document.createElement('span')
    group.className='claimGroup'
    const label=document.createElement('button')
    label.type='button'
    label.setAttribute('aria-expanded','false')
    label.textContent=ids.length+' 处原文'
    group.append(label,refs)
    fragment.append(group)
   }else fragment.append(refs)
   cursor=match.index+match[0].length
  }
  if(cursor){fragment.append(value.slice(cursor));node.replaceWith(fragment)}
 }
 return template.innerHTML
}
export function Markdown({text,report=false}){
 const html=React.useMemo(()=>report?reportHTML(text):escMD(text),[text,report])
 function expand(e){
  const button=e.target.closest('.claimGroup > button')
  if(button)button.setAttribute('aria-expanded',String(button.getAttribute('aria-expanded')!=='true'))
 }
 return <div className="mdEcho" onClick={report?expand:undefined} dangerouslySetInnerHTML={{__html:html}}/>
}
function Agenda({calendar}) {
 const now=new Date(),[selected,pick]=useState(date(now)),dates=Array.from({length:7},(_,i)=>new Date(now.getFullYear(),now.getMonth(),now.getDate()-(now.getDay()+6)%7+i))
 const list=(calendar?.events||[]).filter(e=>e.state!=='已取消'&&e.due.startsWith(selected)).sort((a,b)=>a.due.localeCompare(b.due))
 return <><div className="week11">{dates.map(d=><button key={date(d)} aria-pressed={selected===date(d)} onClick={()=>pick(date(d))}><span>{'日一二三四五六'[d.getDay()]}</span><b>{d.getDate()}</b></button>)}</div>
 {list.length?list.map(e=><button className="event11" data-action={e.mid?'meeting':'joinEvent'} data-id={e.mid||e.id} key={e.id}><time>{e.due.slice(11,16)}</time><i/><strong>{e.title}</strong><small>{e.mid?e.state:e.local?'开始':'加入'}</small></button>):<p className="placeholder">{selected===date(now)?'今天':selected.slice(5)} 暂无日程</p>}
 <div className="foot11">{button('calendar','全部日程',CalendarDays,selected+'T12:00')}{button('calendar','预约',Plus,selected+'T12:00','soft')}</div></>
}
function Tasks({items}){
 let list=items.filter(t=>t.kind==='待办'&&t.state!=='已忽略').sort((a,b)=>(a.state==='已完成')-(b.state==='已完成'))
 let n=list.filter(t=>t.state==='已完成').length,p=list.length?Math.round(n/list.length*100):0
 return <><div className="progress11"><strong>{p}%</strong><div><i style={{width:p+'%'}}/></div><small>{n} / {list.length} 已完成</small></div>
 {list.length?<div className="scrollJobs">{list.map(i=><div key={i.id} className={'job11 '+(i.state==='已完成'?'checked':'')}><button aria-label={(i.state==='已完成'?'重新打开':'完成')+i.text} title={i.state==='已完成'?'重新打开':'标记完成'} data-action="done" data-id={i.id}>{i.state==='已完成'?<SquareCheck/>:<Square/>}</button><button title={i.text} data-action="source" data-id={i.id}>{i.text}</button><small>{i.state==='已完成'?i.state:i.progress||i.due||i.owner||i.state}</small></div>)}</div>:<p className="placeholder">会后提取的待办会显示在这里。</p>}
 <div className="foot11">{button('board','进度与计划',ArrowUpRight)}{button('board','全部 '+list.length+' 项',ChevronRight)}</div></>
}
function Pad(){
 const [text,set]=useState(localStorage.getItem('echo.pad')||'')
 return <><textarea aria-label="快速笔记" rows="4" id="quickNote" placeholder="输入想法…" value={text} onChange={e=>{set(e.target.value);localStorage.setItem('echo.pad',e.target.value)}}/><div className="foot11">{button('quickSave','存入笔记',NotebookPen)}</div></>
}
function Tile({kind,state:s,calendar,watch}){
 const last=s.meetings[0],event=watch?.apps?.find(e=>e.signal==='live'&&e.mode!=='off')
 if(kind==='agenda')return <Agenda calendar={calendar}/>
 if(kind==='tasks')return <Tasks items={s.items}/>
 if(kind==='pad')return <Pad/>
 if(kind==='canvas')return <><div className="art11"><div className="waves11">{Array.from({length:32},(_,i)=><i style={{height:(7+Math.abs(Math.cos(i*.45)*Math.sin(i*.72))*28)+'px'}} key={i}/>)}</div><small>{last?.title||'从会议证据开始'}</small><h3>哪些事还没定下来？</h3><p>对照原文，梳理风险、分歧与下一步。</p></div><div className="foot11">{button('canvas','打开画布',Workflow,last?.id,'soft')}{button('brief','会前简报',CalendarDays)}</div></>
 if(kind==='monitor')return <><h3>{event?.name||'正在监听应用状态'}</h3><p>{watch?.apps?.filter(x=>x.mode!=='off').length||0} 个检测规则</p><div className="foot11">{button('detect','管理触发规则',Settings2)}</div></>
 if(kind==='agent')return <><h3>{s.settings.agent?'自动整理已开启':'手动整理'}</h3><p>{s.settings.goal}</p><div className="foot11">{button('agentCenter','运行记录',Workflow)}{button('settings','模型设置',Settings2)}</div></>
 if(kind==='voice')return <><h3>{s.voices.length} 份声纹样本</h3><p>{s.hotkeyStatus}</p><div className="foot11">{button('voice','声纹库',Mic)}{button('settings','配置语音',Settings2)}</div></>
 if(kind==='clips'||kind==='topics')return <><p>{widgets[kind][2]}</p><div className="foot11">{kind==='clips'?button('stars','打开收藏',Quote):button('search','搜索会议',Search)}</div></>
 const m=s.meetings.find(m=>'m'+m.id===kind)
 if(!m)return null
 const report=s.reports.find(x=>x.mid===m.id)
 const facts=s.items.filter(x=>x.m===m.id&&x.state!=='已忽略')
 return <><div className="memo11" role="link" tabIndex={0} data-action="meeting" data-id={m.id} onKeyDown={e=>{if(e.key==='Enter')e.currentTarget.click()}}><h3>{m.title}</h3><Markdown text={report?.body||m.note||facts.slice(0,6).map(t=>'- '+t.text).join('\n')||m.status}/></div>
 <div className="foot11"><small>{report?.phase||m.status} · {facts.filter(x=>x.kind==='待办').length} 项待办</small>{button('meeting','查看会议',ArrowUpRight,m.id)}</div></>
}
function Grid({layout,cols,ids,commit,remove,fold,editing,s,calendar,watch,resize}){
 const root=useRef(null),ref=useRef(null),onSave=useRef(commit)
 onSave.current=commit
 useLayoutEffect(()=>{
  const grid=GridStack.init({column:cols,margin:7,cellHeight:18,animate:!matchMedia('(prefers-reduced-motion: reduce)').matches,float:false,handle:'.grip11',resizable:{handles:'se,e,s'},alwaysShowResizeHandle:true,disableOneColumnMode:true},root.current)
  ref.current=grid
  const save=()=>{
   const out={}
   for(const n of grid.engine.nodes)out[n.el.dataset.key]={x:n.x,y:n.y,w:n.w,h:n.h}
   onSave.current(out)
  }
  grid.on('change',save)
  save()
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches)gsap.fromTo(root.current.querySelectorAll('.tile11'),{opacity:.35,y:6},{opacity:1,y:0,stagger:.025,duration:.21,clearProps:'opacity,transform'})
  return ()=>{grid.offAll();grid.destroy(false);ref.current=null}
 },[])
 function nudge(e,id){
  if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return
  e.preventDefault()
  const n=e.currentTarget.closest('.grid-stack-item').gridstackNode,dx=(e.key==='ArrowRight')-(e.key==='ArrowLeft'),dy=(e.key==='ArrowDown')-(e.key==='ArrowUp')
  ref.current.update(n.el,e.shiftKey?{w:Math.max(3,n.w+dx),h:Math.max(6,n.h+dy)}:{x:Math.max(0,n.x+dx),y:Math.max(0,n.y+dy*4)})
 }
 const saved=layout.layouts[cols]||{}
 const used=ids.filter(id=>saved[id]).map(id=>({...saved[id],h:layout.fold.includes(id)?4:saved[id].h}))
 function place(frame){
  if(frame.x!=null)return
  for(let y=0;;y++)for(let x=0;x<=cols-frame.w;x++){
   if(used.every(r=>r.x>=x+frame.w||r.y>=y+frame.h||x>=r.x+r.w||y>=r.y+r.h)){
    frame.x=x;frame.y=y;used.push(frame);return
   }
  }
 }
 return <div className="grid-stack" ref={root}>{ids.map(id=>{
  const m=s.meetings.find(m=>'m'+m.id===id)
  const [name,I]=widgets[id]||[m?.created.slice(5,16),NotebookText]
  const info=layout.layouts[cols]?.[id]||{},closed=layout.fold.includes(id)
  const frame={...info,w:Math.min(cols,info.w||4),h:closed?4:info.h|| (m?18:16)}
  place(frame)
  return <div key={id} className="grid-stack-item" gs-x={frame.x} gs-y={frame.y} gs-w={frame.w} gs-h={frame.h} gs-min-w={3} gs-min-h={closed?4:7} gs-no-resize={closed?'true':undefined} data-key={id}>
  <div className={'grid-stack-item-content tile11 t-'+id+(closed?' collapsed':'')}>
    <div className="tilehead"><I/><strong title={m?.title||name}>{name}</strong><span role="button" tabIndex={0} className="grip11" aria-label={'拖动'+name} title="拖动排序 · 方向键移动 · Shift + 方向键缩放" onKeyDown={e=>nudge(e,id)}><Grip/></span>
    {editing&&!closed&&run('scale','调整尺寸',Scaling,()=>resize(id))}
    {run('fold',closed?'展开':'收起',closed?ChevronRight:ChevronDown,()=>fold(id))}
    {run('hide','移出首页',X,()=>remove(id))}
    </div>
    {!closed&&<div className="tilebody"><Tile kind={id} state={s} calendar={calendar} watch={watch}/></div>}
  </div></div>
 })}</div>
}


// Adapted from Design 30 client.jsx Tabs, HomePage and MediaTile.
function Tabs({items,active,on}){
 return <div className="tabs">{Object.entries(items).map(([k,s])=><button key={k} aria-pressed={active===k} onClick={()=>on(k)}>{s}</button>)}</div>
}
function Recent30({s,api}){
 const [type,pick]=useState('all'),[videos,list]=useState([]),[query,Q]=useState(''),[limit,L]=useState(6),[error,E]=useState(false)
 useEffect(()=>{let ok=true;api('video',{action:'list'}).then(x=>ok&&list(x)).catch(()=>ok&&E(true));return()=>{ok=false}},[api])
 const media=[...s.meetings.map(x=>({...x,kind:'会议',action:'meeting',excerpt:s.reports.find(y=>y.mid===x.id)?.body||x.status})),
 ...s.notes.map(x=>({...x,kind:'笔记',action:'openNote',excerpt:x.body})),
 ...videos.map(x=>({...x,kind:'视频',action:'openVideo23',excerpt:x.summary||x.platform}))]
 const items=media.filter(x=>(type==='all'||x.kind===type)&&[x.title,x.excerpt].join(' ').toLowerCase().includes(query.trim().toLowerCase())).sort((a,b)=>String(b.updated||b.created||'').localeCompare(String(a.updated||a.created||'')))
 return <section className="recent30"><div className="row"><h2>最近记录</h2><Tabs items={{all:'全部',会议:'会议',笔记:'笔记',视频:'视频'}} active={type} on={k=>{pick(k);L(6)}}/><input aria-label="筛选最近记录" placeholder="筛选标题和摘要" value={query} onChange={e=>{Q(e.target.value);L(6)}}/></div>
 {error&&<small>视频列表暂时不可用</small>}
 <div className="media30">{items.slice(0,limit).map(x=><button key={x.kind+x.id} data-action={x.action} data-id={x.id}><small>{x.kind}　{String(x.updated||x.created||'').slice(0,10)}</small><strong>{x.title||'未命名'}</strong><span>{String(x.excerpt||'').replace(/[#*_]/g,'').slice(0,155)}</span></button>)}</div>
 {!items.length&&<small>{media.length?'没有符合筛选条件的记录':'会议、笔记与视频会汇集在这里'}</small>}
 {items.length>limit&&<button onClick={()=>L(limit+6)}>加载更多</button>}</section>
}
export function Home({state:s,calendar,api}){
 const [model,set]=useState(read),[editing,edit]=useState(false),[drawer,show]=useState(''),[prev,before]=useState(null)
 const [watch,signal]=useState(null),[cols,columns]=useState(12),[rev,rebuild]=useState(0)
 const source=useRef(model),wrap=useRef(null),modal=useRef(null),sizing=useRef(null)
 const [target,chosen]=useState('')
 const meetings=s.meetings.map(m=>'m'+m.id)
 const all=[...Object.keys(widgets),...meetings]
 const ids=[...new Set([...model.order,...model.pinned,...meetings.slice(0,9)])].filter(id=>all.includes(id)&&!model.hidden.includes(id))
 const save=(v,redraw=true)=>{
  source.current=v
  localStorage.setItem('echo.desk.11',JSON.stringify(v))
  if(redraw){set(v);rebuild(n=>n+1)}
 }
 const modify=fn=>{const old=source.current;before(old);const v=structuredClone(old);fn(v);save(v)}
 function toggle(id){
  modify(v=>{
   if(ids.includes(id)){v.hidden=[...v.hidden,id];v.order=v.order.filter(x=>x!==id);v.pinned=v.pinned.filter(x=>x!==id)}
   else{
    v.hidden=v.hidden.filter(x=>x!==id);v.order=[...new Set([...v.order,id])]
    if(id.startsWith('m')&&id!=='monitor')v.pinned.push(id)
   }
   for(let key in v.layouts)delete v.layouts[key][id]
  })
 }
 const commit=out=>{
  const v=source.current,old=v.layouts[cols]||{}
  for(const id of v.fold)if(out[id]&&old[id])out[id].h=old[id].h
  save({...v,layouts:{...v.layouts,[cols]:out}},false)
 }
 const fold=id=>modify(v=>{v.fold=v.fold.includes(id)?v.fold.filter(k=>k!==id):[...v.fold,id]})
 const resize=id=>{chosen(id);show('size')}
 useLayoutEffect(()=>{
  const ob=new ResizeObserver(()=>columns(colFor(wrap.current?.clientWidth||1000)))
  ob.observe(wrap.current)
  return ()=>ob.disconnect()
 },[])
 useEffect(()=>{
  let live=true
  function update(){fetch('/api/watch',{headers:{'X-Session':document.querySelector('meta[name=session]').content}}).then(r=>r.json()).then(a=>{if(live)signal(a)}).catch(()=>{})}
  update();const t=setInterval(update,2800);return()=>{live=false;clearInterval(t)}
 },[])
 useEffect(()=>{if(drawer&&!modal.current?.open)modal.current.showModal()},[drawer])
 const active=watch?.apps?.find(a=>a.signal==='live'&&a.mode!=='off'&&a.phase!=='blocked')
 const running=watch?.apps?.find(a=>['running','possible','waiting'].includes(a.signal)&&a.mode!=='off')
 const title=id=>widgets[id]?.[0]||s.meetings.find(m=>'m'+m.id===id)?.title
 const slot=source.current.layouts[cols]?.[target]||{}
 return <div className="home11" ref={wrap}>
 <div className="banner11"><h1>今天</h1><small>{new Date().toLocaleDateString('zh-CN',{month:'long',day:'numeric',weekday:'long'})}</small><span className="fill11"/>
 <div>{button('new','导入',Upload)}{button('offline','线下会议',Mic)}{button('calendar','预约',CalendarPlus)}</div>
 <div className="launch11">{button('detect','检测会议',AudioLines,'','soft')}{button('joinDialog','加入会议',Video,'','primary')}</div></div>
 <div className="tools11"><i/><button data-action="detect" className="indicator">{active?active.name+' · '+(active.mid?'正在记录':'检测到应用活动'):running?running.name+' · 客户端运行中':'检测到会议时按规则处理'}<Settings2/>检测设置</button>
 <div className="fill11"/>{prev&&<button onClick={()=>{save(prev);before(null)}}><Undo2/>撤销</button>}
 <button className="soft" onClick={()=>show('widgets')}><Plus/>添加卡片</button><button onClick={()=>edit(!editing)}><PanelsTopLeft/>{editing?'完成整理':'整理布局'}</button></div>
 {!editing&&<Welcome recording={!!s.recording} initial={s.welcome&&!s.meetings.length&&!s.recording} hasModel={s.audioReady} Markdown={Markdown}/>}
 {editing&&<div className="tips11">拖动六点手柄混排，拖动右侧、底边或右下角调整大小。按 Shift 和方向键也可缩放。<button onClick={()=>{before(source.current);save(empty())}}>恢复默认布局</button></div>}
 {active&&!active.mid&&!s.recording&&<div className="tips11"><strong>{active.name}</strong>　{active.custom?'已启动，需确认是否为会议':'发现会中活动'}<span className="fill11"/>{button('ignoreSignal','忽略',null,active.key)}{button('monitorRoom','确认记录',Mic,active.key,'soft')}</div>}
 {s.audioReady===false&&<div className="tips11"><AudioLines/>本地转写模型尚未安装。可直接入会录音，结束后补转，也可启用云端转写。{button('speechSettings','配置转写',Settings2)}</div>}
 {s.recording&&<div className="tips11"><Radio/>正在记录，离开首页仍会继续。{button('meeting','返回会议',ArrowUpRight,s.meetings.find(m=>['已暂停','录制中'].includes(m.status))?.id)}{button('pin','置顶小窗',PanelsTopLeft)}</div>}
 <Grid key={[cols,rev,...ids].join(':')} ids={ids} layout={source.current} s={s} calendar={calendar} watch={watch} cols={cols} commit={commit} remove={toggle} fold={fold} resize={resize} editing={editing}/>
 {!s.meetings.length&&<div className="start11"><NotebookPen/><div><h3>记录第一场会议</h3><p>导入录音或粘贴文字，纪要卡片就会出现在这里。</p></div><span className="fill11"/>{button('new','导入会议',Upload)}{button('offline','开始记录',Mic,'','soft')}</div>}
 <div className="footer11"><button onClick={()=>show('meetings')}><Plus/>添加会议纪要</button>{button('library','查看会议库',ArrowUpRight)}</div>
 {!editing&&<Recent30 s={s} api={api}/>}
 <dialog className="picker11" ref={modal} onClose={()=>show('')}><div className="row between"><h2>{drawer==='size'?'调整卡片大小':'添加卡片'}</h2><button onClick={()=>modal.current.close()}>完成</button></div>
 {drawer==='size'?<form ref={sizing} onSubmit={e=>{e.preventDefault();let v=new FormData(e.currentTarget);modify(a=>{a.layouts[cols][target]={...slot,w:+v.get('w'),h:+v.get('h')}});modal.current.close()}}>
 <p>{title(target)}</p><label>宽度（共 {cols} 格）<input type="number" required name="w" defaultValue={slot.w||4} min="3" max={cols}/></label>
 <label>高度（每格 18 像素）<input type="number" required name="h" min="7" max="120" defaultValue={slot.h||16}/></label><button className="primary" type="submit">应用尺寸</button></form>:<>
 <div className="row"><button className={drawer==='widgets'?'soft':''} onClick={()=>show('widgets')}>小组件</button><button className={drawer==='meetings'?'soft':''} onClick={()=>show('meetings')}>会议纪要</button></div>
 <p>移出只影响首页，原始记录仍在。两类卡片可自由混排。</p>
 {(drawer==='widgets'?Object.keys(widgets):meetings).map(id=>{const w=widgets[id],I=w?.[1]||NotebookText
 return <div className="catalogItem" key={id}><I/><div className="fill11"><strong>{title(id)}</strong><small>{w?.[2]||s.meetings.find(m=>'m'+m.id===id)?.created}</small></div><button data-tile={id} className={ids.includes(id)?'':'soft'} onClick={()=>toggle(id)}>{ids.includes(id)?'移出':'添加'}</button></div>})}
 {drawer==='meetings'&&!meetings.length&&<p>暂无会议，先导入或开始记录。</p>}
 <button onClick={()=>{before(source.current);save(empty())}}>恢复默认布局</button></>}
 </dialog>
 </div>
}

