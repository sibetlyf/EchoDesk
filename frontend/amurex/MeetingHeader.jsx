// Local adaptation of the transcript title and metadata from meetings/[id]/page.js.
import {FileText,Calendar,Clock,Pin} from 'lucide-react'
export function MeetingHeader({m,links,audio,starting,disconnected}){
 const transcript={...m,date:m.created.slice(0,10),time:m.created.slice(11,16)}
 const recording=['录制中','已暂停'].includes(m.status)
 return <header className="meeting-header">
 <div><h1><FileText size={22}/>{transcript.title}</h1>
 <div className="metadata">
                  <span className="flex items-center gap-1">
                    <Calendar className="h-4 w-4" />
                    {transcript.date}
                  </span>
                  <span className="flex items-center gap-1">
                    <Clock className="h-4 w-4" />
                    {transcript.time}
                  </span>
 <span>{m.status}</span></div></div>
 <div className="row">
 <button data-action="exportText">导出逐字稿</button>
 <button data-action="voiceHub" className="soft">声纹识别与保存</button>
 <button data-action="audit30" className="soft">审核记录</button>
 {['准备中','录制中','已暂停'].includes(m.status)&&<button data-action="clip30">音频片段</button>}
 <button data-action="agentFlow"  className="soft">自主任务</button>
 {(window.chrome?.webview||window.documentPictureInPicture)&&<button data-action="pin" aria-label="置顶小窗"><Pin size={15}/>置顶小窗</button>}
 {links&&<button data-action="rejoin" disabled={starting} data-id={links.numbered&&m.status==='准备中'?'retry':''}>{starting?'正在入会…':['已整理','已中断','复核中','收尾中'].includes(m.status)?'重新入会 · 新建记录':links.numbered?m.status==='准备中'?'重新核对入会':'打开客户端':'打开会议链接'}</button>}
 {m.status==='准备中'?<><button className="primary" data-action="recordRoom">开始录音</button><button data-action="stop">结束会议</button></>:
 recording?<><button disabled={disconnected} data-action={m.status==='录制中'?'pause':'resume'}>{disconnected?'等待重连':m.status==='录制中'?'暂停':'继续'}</button><button data-action="stop" className="primary">结束会议</button></>:
 <>{m.status==='已中断'&&<button data-action="resumeFile">继续转写</button>}
 {audio&&['已整理','已中断','复核中'].includes(m.status)&&<button data-action="review12" data-id={m.id} className="soft">全轨复核与认人</button>}
 {m.status==='已整理'&&audio&&<button data-action="rematch">重识别声纹</button>}
 <button data-action="export">导出纪要</button>
 {['已整理','已中断'].includes(m.status)&&<button data-action="delete" className="danger">删除</button>}</>}
 </div></header>
}
