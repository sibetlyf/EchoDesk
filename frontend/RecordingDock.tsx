import {RecordingPill} from './yogurt/RecordingPill'
import {useRecordingTime} from './yogurt/RecordingTime'
import {Pause,Play,Square} from 'lucide-react'
type Recording = NonNullable<Parameters<typeof useRecordingTime>[0]> & {networkHold?:boolean}
type DockProps = {meeting:{id:string;title:string;status:string};recording:Recording|null}
export function Dock({meeting:m,recording}:DockProps){
 const time=useRecordingTime(recording)
 const paused=m.status==='已暂停'
 return <RecordingPill expanded muted={paused} time={time}>
 <button data-action="meeting" data-id={m.id} className="dock-title">{m.title}</button>
 {recording?.networkHold?<small className="dockWait17">等待重连</small>:<button data-action="dockToggle" data-id={m.id} aria-label={paused?'继续录制':'暂停录制'}>{paused?<Play size={15}/>:<Pause size={15}/>}</button>}
 <button data-action="dockStop" data-id={m.id} aria-label="结束"><Square size={13} fill="currentColor"/></button></RecordingPill>
}
