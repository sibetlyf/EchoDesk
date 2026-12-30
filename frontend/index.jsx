import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'
import {CircleCheck} from 'lucide-react'
import {Agenda} from './yogurt/Agenda'
import {Dock} from './RecordingDock'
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
import VideoNotes from './VideoNotes'
let videoApi,openSaved
import {Navigation} from './Navigation'
import {MinimalHome,AgentCenter} from './Minimal'
import {Library} from './Library'
export function navigation(page){
 mount('navigation',<Navigation page={page} notes={snapshotState?.notes||[]}/>)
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
 const ui=pageName==='agentCenter'?<AgentCenter state={snapshotState}/>:pageName==='hub'&&snapshotState.settings.minimal?<MinimalHome calendar={calendar} state={snapshotState}/>:pageName==='video'?<VideoNotes state={snapshotState} api={videoApi} openSaved={openSaved}/>:pageName==='hub'?<Home api={videoApi} state={snapshotState} calendar={calendar}/>:pageName==='library'?<Library state={snapshotState}/>:null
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
 for(const id of ['choices28','llm-store','model-center','events','meeting-header','lines','partial','summary11'])if(roots.has(id)){roots.get(id).unmount();roots.delete(id);elements.delete(id)}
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
 mount(id,<Markdown text={text} report={id==='summary11'}/>)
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
