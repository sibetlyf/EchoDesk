import {useState} from 'react'
import {Search} from 'lucide-react'
import {MeetingGrid} from './amurex/MeetingGrid'

type Meeting = {id:string;title:string;created:string;status:string}
type LibraryState = {
  settings?:{minimal?:boolean}
  meetings: Meeting[]
  reports: {mid:string;body:string;nid?:number}[]
  notes: {meeting?:string;title:string}[]
  items: {m:string;state:string;text:string}[]
}
const open = (m:Meeting) => !['已整理','已中断'].includes(m.status)
export function Library({state:s}:{state:LibraryState}){
 const [query,setQuery]=useState(''),[filter,setFilter]=useState('全部')
 // Index the snapshot once, including only the first visible item per meeting.
 const reports = new Map(s.reports.map(r=>[r.mid,r]))
 const filed = new Set(s.notes.map(n=>JSON.stringify([n.meeting,n.title])))
 const first = new Map<string,string>()
 for(const item of s.items){
   if(item.state!=='已忽略'&&!first.has(item.m))first.set(item.m,item.text)
 }
 const data = s.meetings.map(m=>{
   const report = reports.get(m.id)
   return {...m, stored:!!report?.nid || filed.has(JSON.stringify([m.id,m.title+' · 纪要'])),
     date:m.created.slice(0,10),time:m.created.slice(11,16),
     summary:report?.body || first.get(m.id) || '等待整理'}
 })
 const filtered=data.filter(m=>(filter==='全部'||(filter==='进行中'?open(m):!open(m)))&&(m.title+m.date+m.summary).toLowerCase().includes(query.trim().toLowerCase()))
 return <div className="archive"><header><h1>会议库</h1><button className="primary" data-action="new">＋ 导入会议</button></header>
 <div className="archive-controls"><label><Search size={18}/><input aria-label="搜索会议" placeholder="搜索会议标题、日期和纪要" value={query} onChange={e=>setQuery(e.target.value)}/></label>
 <div>{['全部','进行中','已结束'].map(k=><button key={k} aria-pressed={k===filter} onClick={()=>setFilter(k)}>{k}</button>)}</div></div>
  {filtered.length?s.settings?.minimal?<section className="leanArchive">{filtered.map(m=>
   <article className="leanRow" key={m.id}>
    <time>{m.date.slice(5)}　{m.time}</time>
    <button data-action="meeting" data-id={m.id}><strong>{m.title}</strong></button>
    {m.stored&&<small>已归档</small>}
    {['已整理','已中断','准备中'].includes(m.status)&&<button data-action="libraryDelete" aria-label={'删除会议 '+m.title} data-id={m.id}>删除</button>}
   </article>)}</section>:<MeetingGrid filteredTranscripts={filtered}/>:<p className="empty">{data.length?'没有匹配的会议':'还没有会议'}</p>}</div>
}
