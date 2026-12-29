import {useState} from 'react'
import {CalendarDays, Mic, Layers, Sparkles} from 'lucide-react'

// V30 Choices28. Keep the same form mounted so switching steps preserves unsaved keys.
type Tab = 0 | 1 | 2 | 3
type Intent = [string, string, typeof Mic, Tab[]]
const intents: Intent[] = [
 ['会议纪要','按模板整理、提取待办和决策',CalendarDays,[1,0,2]],
 ['语音输入','将说话内容转为文字和提醒',Mic,[1,2]],
 ['视频理解','整理字幕、章节和思维导图',Layers,[0,1]],
 ['笔记与问答','改写、提问和智能操作',Sparkles,[0,3]]
]
const steps=['语言模型','语音转写','自动化与快捷键','本地模型库']
function visit(tab:Tab){
 document.querySelector<HTMLButtonElement>('.configTabs [data-id="'+tab+'"]')?.click()
 document.querySelector<HTMLElement>('#config [data-tab="'+tab+'"] :is(input:not([type=hidden]),select,button):enabled')?.focus({preventScroll:true})
}
export function Choices28(){
 const [current,choose]=useState<number|null>(null)
 return <section className="intent30">
  <header><strong>你想先用什么？</strong><small>只配置需要的功能</small></header>
  <div className="choices28">{intents.map(([name,desc,Icon,tabs],i)=>
   <button key={name} aria-pressed={current===i} onClick={()=>{choose(i);visit(tabs[0])}}>
    <Icon size={21}/><strong>{name}</strong><small>{desc}</small>
   </button>)}</div>
  {current!==null&&<div className="steps30" key={current}>
   {intents[current][3].map((tab,i)=><button key={tab} onClick={()=>visit(tab)}>{i+1} · {steps[tab]}</button>)}
   <small>按需选配，最后保存设置</small>
   <button onClick={()=>choose(null)}>收起</button>
  </div>}
 </section>
}
