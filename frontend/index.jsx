import {useState} from 'react'
import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'
import {AudioLines, BookOpen, LayoutGrid, NotebookPen, Search, CalendarDays, Fingerprint, Settings2, Pin, ArrowUpRight, Mic, Upload, CalendarPlus, Video, Pause, Play, Square, CircleCheck, ChevronRight, ListChecks} from 'lucide-react'
import {Card,CardContent,CardHeader,CardTitle} from './amurex/Card'
import {MeetingGrid} from './amurex/MeetingGrid'
import {Agenda} from './yogurt/Agenda'
import {RecordingPill} from './yogurt/RecordingPill'
import {useRecordingTime} from './yogurt/RecordingTime'
import {publish} from './meter'
import './workspace.css'
import {ModelCenter,asrName,LanguageCatalog} from './ModelCenter'
import {Choices28} from './SettingsFlow'
export function modelView(settings,request){mount('choices28',<Choices28/>);mount('llm-store',<LanguageCatalog request={request}/>);mount('model-center',<ModelCenter settings={settings} request={request}/>)}

const roots=new Map(),elements=new Map()
function mount(id,ui){
 const el=document.getElementById(id)
 if(!el)return
 if(roots.has(id)&&elements.get(id)!==el){roots.get(id).unmount();roots.delete(id);elements.delete(id)}
 if(!roots.has(id)){roots.set(id,createRoot(el));elements.set(id,el)}
 flushSync(()=>roots.get(id).render(ui))
}
import {Home,Markdown} from './Desk'
import {PanelLeft,House,NotebookText,ClipboardList,Workflow,SunMoon} from 'lucide-react'
import VideoNotes from './VideoNotes'
let videoApi,openSaved
const nav=[['hub','首页',House],['library','会议库',BookOpen],['video','视频笔记',Video],['notes','笔记与知识',NotebookPen],['board','工作台',LayoutGrid],['agentCenter','会议 Agent',Workflow]]
const extra=[['capture19','速记',NotebookPen],['detect','会议检测',AudioLines],['search','跨会检索',Search],['voice','语音与声纹',Mic],['settings','设置',Settings2]]
const navItem=page=>([key,name,Icon])=><button key={key} aria-label={name} title={name} data-action={key} aria-current={(page==='meeting'?'hub':page)===key?'page':undefined}><Icon size={17}/><span>{name}</span></button>
export function navigation(page){
 mount('navigation',<><div className="logo"><em><AudioLines/></em><b>回声</b><button aria-label="收起或展开左栏" data-action="rail"><PanelLeft size={16}/></button></div>{nav.map(navItem(page))}
 {page==='notes'&&<>{navItem(page)(['knowledge12','知识库',BookOpen])}{['收件箱','高级画布','插件','Git 同步'].map(k=><button key={k} title={k} data-action="noteTool22" data-id={k}><Workflow size={15}/><span>{k}</span></button>)}</>}
 {snapshotState?.notes?.length>0&&<section className="recent22"><small>最近笔记</small>{snapshotState.notes.slice(0,3).map(n=><button key={n.id} title={n.title} data-action="openNote" data-id={n.id}><NotebookText size={14}/><span>{n.title||'未命名笔记'}</span></button>)}</section>}
 <small className="more22">更多工具</small>{extra.map(navItem(page))}<button data-action="appearance" title="外观与字体"><SunMoon size={17}/><span>外观与字体</span></button></>)
}
const snapshot=(s,m)=>s.reports.find(x=>x.mid===m.id)
const entries=(s,m)=>s.items.filter(i=>i.m===m.id&&i.state!=='已忽略')
const open=m=>!['已整理','已中断'].includes(m.status)
function Library({state:s}){
 const [query,setQuery]=useState(''),[filter,setFilter]=useState('全部')
 const data=s.meetings.map(m=>({...m,stored:!!snapshot(s,m)?.nid||s.notes.some(n=>n.meeting===m.id&&n.title===m.title+" · 纪要"),date:m.created.slice(0,10),time:m.created.slice(11,16),summary:snapshot(s,m)?.body||entries(s,m)[0]?.text||'等待整理'}))
 const filtered=data.filter(m=>(filter==='全部'||(filter==='进行中'?open(m):!open(m)))&&(m.title+m.date+m.summary).toLowerCase().includes(query.trim().toLowerCase()))
 return <div className="archive"><header><h1>会议库</h1><button className="primary" data-action="new">＋ 导入会议</button></header>
 <div className="archive-controls"><label><Search size={18}/><input aria-label="搜索会议" placeholder="搜索会议标题、日期和纪要" value={query} onChange={e=>setQuery(e.target.value)}/></label>
 <div>{['全部','进行中','已结束'].map(k=><button key={k} aria-pressed={k===filter} onClick={()=>setFilter(k)}>{k}</button>)}</div></div>
 {filtered.length?<MeetingGrid filteredTranscripts={filtered}/>:<p className="empty">{data.length?'没有匹配的会议':'还没有会议'}</p>}</div>
}
function Calendar({calendar,jump}){
 return <><Agenda events={calendar.events} jump={jump}>{events=>events.length?events.map(e=><div className="agenda-entry" key={e.id}><time>{e.due.slice(11,16)}</time>
 <div><h3>{e.title}</h3><small>{e.state}</small><div className="row">
 {e.auto&&['正在打开','正在核验入会','等待客户端显示会议号和音视频设置'].includes(e.state)&&<button data-action="cancel" data-id={e.id}>终止入会</button>}
 {e.mid&&<button data-action="meeting" data-id={e.mid}>查看会议</button>}
 {e.state==='会议提及'?<button data-action="cancel" data-id={e.id}>移出日历</button>:e.state==='已计划'?<><button data-action="joinEvent" data-id={e.id} className="primary">{e.local?'开始会议':'立即加入'}</button><button data-action="cancel" data-id={e.id}>取消日程</button></>:!e.local&&!e.mid&&<button data-action="joinEvent" data-id={e.id}>重新打开</button>}</div></div></div>):<p className="empty">当天没有安排</p>}</Agenda>
 <div className="connections">{calendar.platforms.map(p=><div key={p.id}><CircleCheck size={14} color={p.running?'#81dcbb':'#77717f'}/>{p.name}<small>{p.status}</small></div>)}</div></>
}
let calendar, lastJump, pageName, snapshotState
function renderPage(){
 const ui=pageName==='video'?<VideoNotes state={snapshotState} api={videoApi} openSaved={openSaved}/>:pageName==='hub'?<Home api={videoApi} state={snapshotState} calendar={calendar}/>:pageName==='library'?<Library state={snapshotState}/>:null
 mount('reactPage',ui)
 document.getElementById('reactPage').hidden=!ui
 document.getElementById('legacy').hidden=!!ui
 if(pageName==='calendar'&&calendar)mount('events',<Calendar calendar={calendar} jump={lastJump}/>)
}
export function pageView(page,state,api,open){
 videoApi=api;openSaved=open
 if(page!=='calendar')lastJump=undefined
 pageName=page;snapshotState=state;navigation(page);renderPage()
}
export function calendarView(data,jump){
 calendar=data
 if(jump)lastJump=new Date(jump).getTime()
 renderPage()
}
export function clearAgenda(){
 for(const id of ['llm-store','model-center','events','meeting-header','lines','partial','summary11'])if(roots.has(id)){roots.get(id).unmount();roots.delete(id);elements.delete(id)}
}
function Dock({meeting:m,recording}){
 const time=useRecordingTime(recording)
 const paused=m.status==='已暂停'
 return <RecordingPill expanded muted={paused} time={time}>
 <button data-action="meeting" data-id={m.id} className="dock-title">{m.title}</button>
 {recording?.networkHold?<small className="dockWait17">等待重连</small>:<button data-action="dockToggle" data-id={m.id} aria-label={paused?'继续录制':'暂停录制'}>{paused?<Play size={15}/>:<Pause size={15}/>}</button>}
 <button data-action="dockStop" data-id={m.id} aria-label="结束"><Square size={13} fill="currentColor"/></button></RecordingPill>
}
export function recordingView(s){
 const m=s.meetings.find(x=>['录制中','已暂停'].includes(x.status))
 mount('active',m?<Dock key={m.id} meeting={m} recording={s.recording}/>:null)
 publish(s.recording?.level||0)
}
import {MeetingHeader} from './amurex/MeetingHeader'
import {Transcript,Partial} from './yogurt/Transcript'
export function meetingHeader(state,m){
 if(!m)return
 const room=state.rooms.find(r=>r.mid===m.id)
 const starting=m.status==='准备中'&&['正在打开','等待客户端显示会议号和音视频设置','已提交，等待主持人准入','已提交加入请求','等待放行'].includes(state.joinStatus)
 mount('meeting-header',<MeetingHeader m={m} links={room} starting={starting} disconnected={state.connection?.phase==='gap'} audio={state.lines.some(l=>l.track!=='text')}/>)
}
export function meetingView(state,m,live,visible=state.lines){
 meetingHeader(state,m)
 mount('lines',<Transcript lines={visible} live={live}/>)
 partialView(state.partial)
}
export function partialView(partial){mount('partial',<Partial partial={partial}/>)}

export function markdown(id,text){
 if(!document.getElementById(id))return
 mount(id,<Markdown text={text}/>)
}

import {MessageProcessor} from '@a2ui/web_core'
import {basicCatalog} from '@a2ui/web_core/catalogs/basic/v1'
import {A2uiSurface,MarkdownComponentContext} from '@a2ui/react'
import {injectStyles} from '@a2ui/react/styles'
let disposeSurface
function Literal({markdown}){return <span style={{whiteSpace:'pre-wrap'}}>{markdown}</span>}
export function closeCanvas(){disposeSurface?.();disposeSurface=null}
export function renderCanvas(d,send){
 closeCanvas()
 injectStyles()
 const p=new MessageProcessor([basicCatalog])
 for(const packet of d.packets)p.processMessages([packet])
 const surface=p.model.surfacesMap.get(d.surface)
 if(!surface)throw Error('画布未能载入')
 const subscription=surface.onAction.subscribe(async event=>{
   if(event.surfaceId!==d.surface)return
   try{
     const feedback=await send(event)
     if(feedback&&p.model.surfacesMap.has(d.surface))p.processMessages([{version:'1.0',updateDataModel:{surfaceId:d.surface,path:'/status',value:feedback}}])
   }catch(e){send({name:'error',context:{message:e.message}})}
 })
 disposeSurface=()=>{
   subscription.unsubscribe()
   if(roots.has('composition')){roots.get('composition').unmount();roots.delete('composition');elements.delete('composition')}
   p.processMessages([{version:'1.0',deleteSurface:{surfaceId:d.surface}}])
 }
 mount('composition',<article className="a2ui-container"><MarkdownComponentContext.Provider value={Literal}><A2uiSurface surface={surface}/></MarkdownComponentContext.Provider></article>)
}

import {Notebook} from './Notebook'
export function notebookView(ctx){
 if(roots.has('nbHost')){roots.get('nbHost').unmount();roots.delete('nbHost');elements.delete('nbHost')}
 if(ctx)mount('nbHost',<Notebook ctx={ctx}/>)
}
