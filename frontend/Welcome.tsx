import React,{useState,useEffect,useRef} from 'react'
import {AudioLines,CalendarDays,ChevronRight,Check,ArrowLeft,FileText,RotateCcw,Play,ArrowUpRight,NotebookText,Radio,CheckCheck} from 'lucide-react'
import './Welcome.css'
const chapters=[
 ['发现会议','从一场评审会开始','开启检测规则后，回声会在已选的会议软件开始通话时提醒你。录音前，请先获得参会者同意。','模拟开始记录'],
 ['实时转写','听清谁说了什么','有了本地转写和说话人分离模型，就能按发言人阅读。声音不够清楚时会保留匿名。','看看会议联动'],
 ['会议联动','从发言中找到下一步','选一项，看看它来自哪句原话。这里可以试着勾选任务，不会影响你的工作台。','生成示例纪要'],
 ['会后纪要','把进度放进纪要','结束录音后，回声会按设置复核录音，再用你选的模板整理纪要。你随时可以回听、核对和修改。','完成体验']
]
type Card = {kind:string; label:string; value:string; owner:string; text:string}
type Tour = {title:string;task:{owner:string};body:string; cards:Card[]; lines:{id:number; start:number; speaker:string; text:string}[]}
type Props = {initial:boolean; hasModel:boolean; Markdown:React.ComponentType<{text:string}>; recording:boolean}
async function tour(method:'GET'|'POST'):Promise<Tour>{
 const r=await fetch('/api/tour',{method,headers:{'X-Session':document.querySelector<HTMLMetaElement>('meta[name=session]')?.content ?? ''}})
 if(!r.ok)throw Error()
 return r.json()
}
function Promo({recording}:Pick<Props,"recording">){
 const modal=useRef<HTMLDialogElement>(null),video=useRef<HTMLVideoElement>(null)
 const [failed,setFailed]=useState(false)
 function stop(){
  const v=video.current
  if(v?.hasAttribute('src')){v.pause();v.removeAttribute('src');v.load()}
 }
 function play(){
  if(recording)return
  setFailed(false)
  if(!video.current||!modal.current)return
  modal.current.showModal()
  const v=video.current
  v.src='/promo/EchoDesk-Promo.mp4'
  v.play().catch(e=>{if(e.name==='NotSupportedError')setFailed(true)})
 }
 useEffect(()=>{if(recording&&modal.current?.open){stop();modal.current.close()}},[recording])
 useEffect(()=>{
  const v=video.current
  if(!v)return
  const hide=()=>{if(document.hidden)v.pause()}
  document.addEventListener('visibilitychange',hide)
  return ()=>{document.removeEventListener('visibilitychange',hide);v.pause();v.removeAttribute('src');v.load()}
 },[])
 return <>
  <button type="button" className="promoOpen" onClick={play} disabled={recording} aria-label="观看 EchoDesk 宣传片，40 秒">
   <span className="promoCover"><img src="/promo/EchoDesk-Poster.jpg" alt=""/><Play fill="currentColor"/></span>
   <span><strong>40 秒看懂回声</strong><small>{recording?'录音结束后可播放':'观看宣传片'}</small></span>
  </button>
  <dialog ref={modal} className="promoMovie" aria-label="EchoDesk 宣传片" onClose={stop} onClick={e=>{if(e.target===modal.current)modal.current.close()}}>
   <div><strong>回声 EchoDesk</strong><span>产品演示 · 00:40</span><button type="button" onClick={()=>modal.current?.close()} aria-label="关闭宣传片">关闭 ×</button></div>
   <video ref={video} preload="none" playsInline controls poster="/promo/EchoDesk-Poster.jpg" onError={e=>{if(e.currentTarget.hasAttribute('src'))setFailed(true)}}/>
   {failed&&<p>当前环境无法播放，<a href="/promo/EchoDesk-Promo.mp4" download>保存宣传片到本机</a></p>}
  </dialog>
 </>
}
export default function Welcome({initial,hasModel,Markdown,recording}:Props){
 const [open,toggle]=useState(initial),[stage,show]=useState(0),[d,load]=useState<Tour|null>(null)
 const [error,failed]=useState(''),[picked,choose]=useState('任务进度'),[done,mark]=useState(false)
 const [retry,again]=useState(0)
 useEffect(()=>{
  if(!open)return
  let live=true
  tour('GET').then(x=>{if(live)load(x)}).catch(()=>{if(live)failed('示例暂时无法载入')})
  return()=>{live=false}
 },[open,retry])
 const close=async (action?:string)=>{
  try{
   await tour('POST')
   toggle(false);load(null);show(0);mark(false);choose('任务进度');failed('')
   if(action)document.querySelector<HTMLElement>('[data-action="'+action+'"]')?.click()
  }catch{failed('未能保存体验状态，请重试')}
 }
 if(!open)return <div className="replay14"><Promo recording={recording}/><a href="/guide.html" target="_blank" rel="noopener"><FileText size={15}/>操作手册</a><button onClick={()=>toggle(true)}><Play/>新手体验</button></div>
 const [,title,info,next]=chapters[stage]
 const cards=d?.cards||[],task=cards.find(r=>r.kind==='任务进度'),event=cards.find(r=>r.kind==='日程'),doc=cards.find(r=>r.kind==='资料')
 const detail=cards.find(x=>x.kind===picked)
 return <section className="tour14" aria-label="新手体验">
  <div className="tourTop"><Promo recording={recording}/><span><AudioLines/>新手体验</span><small>示例数据 · 不录音，不写入工作区</small><a href="/guide.html" target="_blank" rel="noopener">操作手册</a><button className="link" onClick={()=>close()}>{initial?'跳过引导':'退出体验'}</button></div>
  <div className="tourContent">
   <div className="tourCopy">
    <div className="tourSteps">{chapters.map(([name],i)=><button key={name} aria-label={name} aria-current={stage===i?'step':undefined} onClick={()=>show(i)}><i/>{name}</button>)}</div>
    <h2 aria-live="polite">{title}</h2><p>{info}</p>
    <div className="row">{stage>0&&<button aria-label="上一步" onClick={()=>show(stage-1)}><ArrowLeft/></button>}
      <button className="primary" disabled={!d} onClick={()=>stage===3?close():show(stage+1)}>{next}{stage===3?<Check/>:<ChevronRight/>}</button>
      {stage===3&&<button onClick={()=>close(hasModel?'detect':'settings')}>{hasModel?'配置检测':'配置模型'}<ArrowUpRight/></button>}
    </div>
    {error&&<div role="alert">{error}<button onClick={()=>{failed('');again(retry+1)}}><RotateCcw/>重试</button></div>}
   </div>
   <div className="tourFrame" data-stage={stage} key={stage}>
    {!d?<small>正在准备示例…</small>:stage===0?<div className="tourInvite">
     <div className="tourHead"><Radio/>模拟检测到会议<span/>14:00 – 14:30</div>
     <h3>{d.title}</h3>
     <div className="tourPeople"><i>林</i><i>陈</i>林遥、陈可</div>
     <div className="tourWave" aria-hidden="true">{Array.from({length:58},(_,i)=><i key={i} style={{'--h':(4+Math.abs(Math.cos(i*.27)*Math.sin(i*.75))*47)+'px',animationDelay:-i*.13+'s'} as React.CSSProperties}/>)}</div>
    </div>:stage===1?<div>
     <div className="tourHead"><AudioLines/>示例逐字稿<span/>{d.lines.length} 段发言</div>
     {d.lines.map((l,i)=><div className="tourLine" key={l.id} style={{animationDelay:i*.1+'s'}}><time>00:{String(l.start/16000).padStart(2,'0')}</time><strong>{l.speaker}</strong>{l.text}</div>)}
    </div>:stage===2?<div>
     <div className="tourHead"><CheckCheck/>从原话提取<span/>3 项联动</div>
     {([[task,done?'已完成':'工作台',d.task.owner+' · 星河测试报告',done?'100%':task?.value,Check],[event,'日历',event?.label,'明天 15:00',CalendarDays],[doc,'知识库',doc?.label,'打开依据',FileText]] as [Card|undefined,string,string|undefined,string|undefined,typeof Check][]).map(([r,label,name,value,Icon])=>r&&<button className="tourPick" key={r.kind} aria-pressed={picked===r.kind} onClick={()=>{choose(r.kind);if(r===task)mark(!done)}}><Icon/><small>{label}</small><b>{name}</b><span>{value}</span></button>)}
     <p className="tourEvidence">{detail?.text}{detail===doc&&'　'+doc?.value}</p>
    </div>:<div><div className="tourHead"><NotebookText/>示例纪要<span/>原话快照</div><Markdown text={d.body}/></div>}
   </div>
  </div>
 </section>
}
