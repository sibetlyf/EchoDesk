import {useState} from 'react'
import {CalendarDays, Check, ChevronLeft, ChevronRight, Circle, CircleCheck, ListChecks, Sparkles} from 'lucide-react'

type Item = {id:number;kind:string;state:string;text:string;progress?:string;due?:string}
type State = {
 items:Item[]
 meetings:{id:string;title:string;created:string;status:string}[]
 reports:{mid:string;phase:string;body:string}[]
}
type Schedule = {events:{id:number;mid?:string;title:string;due:string;state:string;local:boolean}[]}
function localDate(d:Date){
 return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')
}

export function MinimalHome({state,calendar}:{state:State;calendar?:Schedule}){
 const [offset,move]=useState(0)
 const day=new Date()
 day.setDate(day.getDate()+offset)
 const key=localDate(day)
 const events=(calendar?.events||[]).filter(e=>e.state!=='已取消'&&e.due.startsWith(key)).sort((a,b)=>a.due.localeCompare(b.due))
 const jobs=state.items.filter(i=>i.kind==='待办'&&i.state!=='已忽略')
 const done=jobs.filter(i=>i.state==='已完成').length
 const [showDone,toggle]=useState(false)
 const list=jobs.filter(i=>(i.state==='已完成')===showDone)
 return <div className="leanHome">
  <section><header><CalendarDays/><h2>日程</h2>
   <button aria-label="前一天" onClick={()=>move(offset-1)}><ChevronLeft/></button>
   <button title="返回今天" onClick={()=>move(0)}>{offset===0?'今天 · ':''}{day.toLocaleDateString('zh-CN',{month:'short',day:'numeric',weekday:'short'})}</button>
   <button aria-label="后一天" onClick={()=>move(offset+1)}><ChevronRight/></button>
   <button className="soft" data-action="calendar" data-id={key+'T12:00'}>预约</button></header>
   {events.map(e=><button key={e.id} className="leanRow" data-action={e.mid?'meeting':'joinEvent'} data-id={e.mid||e.id}><time>{e.due.slice(11,16)}</time><strong>{e.title}</strong><ChevronRight/></button>)}
   {!events.length&&<p>暂无日程</p>}</section>
  <section><header><CircleCheck/><h2>任务进度</h2><button data-action="board">全部任务 <ChevronRight/></button></header>
   <strong className="leanCount">{done} <small>/ {jobs.length} 已完成</small></strong>
   <progress max={jobs.length||1} value={done} aria-label="任务完成进度"/>
   {jobs.filter(i=>i.progress&&i.state!=='已完成').slice(0,3).map(i=><button className="leanRow" key={i.id} data-action="source" data-id={i.id}><strong>{i.text}</strong>{i.progress}</button>)}</section>
  <section><header><ListChecks/><h2>清单</h2>
   {[false,true].map(v=><button key={String(v)} aria-pressed={showDone===v} onClick={()=>toggle(v)}>{v?'已完成':'待处理'} {v?done:jobs.length-done}</button>)}</header>
   {list.map(i=><div className="leanRow" key={i.id}>
    <button aria-label={(showDone?'重新打开':'完成')+i.text} data-action="done" data-id={i.id}>{showDone?<Check/>:<Circle/>}</button>
    <button data-action="source" data-id={i.id}>{i.text}</button><small>{i.due}</small></div>)}
   {!list.length&&<p>{showDone?'还没有已完成任务':'没有待处理事项'}</p>}</section>
 </div>
}

export function AgentCenter({state}:{state:State}){
 const [query,set]=useState('')
 const reports=new Map(state.reports.map(r=>[r.mid,r]))
 const meetings=state.meetings.filter(m=>m.title.toLowerCase().includes(query.trim().toLowerCase()))
 return <section className="agentDesk">
  <header><Sparkles/><h1>会议 Agent</h1>
    <button data-action="coLive">会中代答</button>
    <button data-action="auditSettings">自动化设置</button>
    <button className="primary" data-action="new">导入会议</button></header>
  <input type="search" aria-label="筛选会议" placeholder="按会议名称搜索" value={query} onChange={e=>set(e.target.value)}/>
  {meetings.map(m=>{
   const r=reports.get(m.id)
   return <article className="leanRow" key={m.id}>
    <button data-action="agentMinutes" data-id={m.id}><strong>{m.title}</strong><small>{m.created.slice(0,16)}</small></button>
    {r?.phase.includes('失败')&&<span role="alert">{r.phase}</span>}
    <button data-action="agentMinutes" data-id={m.id}>{r?'查看纪要':'打开会议'}</button>
    <button className="soft" data-action="agentRoom" data-id={m.id}>交给 Agent <ChevronRight/></button>
   </article>
  })}
  {!meetings.length&&<p>{query?'未找到会议':'从一场会议开始'} <button data-action="offline">开始记录</button></p>}
 </section>
}
