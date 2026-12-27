// Yogurt Agenda.tsx, local calendar adapter in place of the Electron calendar bridge.
import {useState,useEffect} from 'react'
import {ChevronLeft,ChevronRight} from 'lucide-react'
import {weekDates,stepAgendaDay,shiftDay} from './agenda.ts'
import './agenda.css'
export function Agenda({events,jump,children}){
 const [selected,setSelected]=useState(()=>shiftDay(Date.now(),0))
 const [weekAnchor,setWeekAnchor]=useState(selected)
 useEffect(()=>{if(jump){setSelected(jump);setWeekAnchor(jump)}},[jump])
 const chosen=new Date(selected),today=new Date().toDateString()
 const relativeDay=Math.round((shiftDay(Date.now(),0)-selected)/86400000)
  const step = (offset: -1 | 1) => {
    const next = stepAgendaDay(selected, weekAnchor, offset)
    setSelected(next.selected); setWeekAnchor(next.weekAnchor)
  }
  return <section className="native-agenda" aria-label={'日程'}>
    <div className="agenda-header">
      <h2>{'日程'}</h2>
      <button className="workspace-button" onClick={() => { const at = shiftDay(Date.now(), 0); setSelected(at); setWeekAnchor(at);  }}>{'今天'}</button>
    </div>
    <div className="agenda-navigation">
      <span className="agenda-month">{new Date(weekAnchor).toLocaleDateString('zh-CN', { month: 'long', year: 'numeric' })}</span>
      <button className="ghost-btn workspace-icon" aria-label={'前一天'} onClick={() => step(-1)}><ChevronLeft size={15} className="rtl:-scale-x-100" /></button>
      <button className="ghost-btn workspace-icon" aria-label={'后一天'} onClick={() => step(1)}><ChevronRight size={15} className="rtl:-scale-x-100" /></button>
    </div>
    <div className="agenda-week" aria-label={'选择日期'}>
      {weekDates(weekAnchor).map((at) => {
        const d = new Date(at)
        return <button key={at} aria-label={d.toLocaleDateString('zh-CN', { weekday: 'long', month: 'long', day: 'numeric' })}
          aria-pressed={d.toDateString() === chosen.toDateString()} aria-current={d.toDateString() === today ? 'date' : undefined}
          onClick={() => { setSelected(at) }}><span>{d.toLocaleDateString('zh-CN', { weekday: 'narrow' })}</span><b>{d.getDate()}</b></button>
      })}
    </div>
    <div className="agenda-day"><h3>{relativeDay === 0 ? '今天' : relativeDay === -1 ? '明天' : chosen.toLocaleDateString('zh-CN', { weekday: 'long' })}</h3><span>{chosen.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })}</span></div>
 <div className="agenda-events">{children(events.filter(e=>new Date(e.due).toDateString()===chosen.toDateString()).sort((a,b)=>a.due.localeCompare(b.due)))}</div>
 </section>
}
