import {extension,toolbar,extras,pulse,afterPage,replyCard} from './extensions.js'
import {notebookView,markdown,modelView,pageView,calendarView,recordingView,clearAgenda,meetingView,meetingHeader,partialView} from './workspace.js'
const platforms=['腾讯会议','移动会议','飞书会议','钉钉会议'].map((name,i)=>({name,id:['wemeet','cloudvideo','feishu','dingtalk'][i]}))
let agendaTarget
function validateMeetingCode(input){
 const code=String(input||'').replace(/[ -]/g,'')
 return {code,ok:/^[0-9]{6,11}$/.test(code)&&!/^0+$/.test(code)}
}
function extractMeetingCode(text){
 const m=text.match(/(?:会议号|会议码|#腾讯会议|移动会议|会议\s*ID|Meeting ID)[：:\s]+([0-9][0-9 -]{5,14})/i)
 return {code:m?.[1]?.trim()}
}
function inviteFields(local=false){
 return '<label>会议平台<select name="platform"><option value="">根据链接识别</option>'+(local?'<option value="local">线下会议 · 仅到点建档</option>':'')+platforms.map(x=>option(x.id,x.name,'')).join('')+'</select></label><label>邀请链接或会议号<input id="roomLink" name="url" placeholder="可粘贴整段邀请，纯数字需选平台"></label><button type="button" data-action="readInvite">识别剪贴板邀请</button><small role="status" class="inviteStatus"></small>'
}
function invitationData(form){
 const d=Object.fromEntries(new FormData(form))
 if(d.platform==='local'){d.url='';return d}
 const url=d.url.replace(/[０-９]/g,c=>String.fromCharCode(c.charCodeAt(0)-65248)).trim()
 if([...url.matchAll(/(?:会议号|会议码|#腾讯会议|移动会议|会议\s*ID|Meeting ID)[：:\s]+([0-9][0-9 -]{5,14})/gi)].map(x=>validateMeetingCode(x[1]).code).filter((x,i,a)=>a.indexOf(x)===i).length>1)throw Error('检测到多个会议号，请只保留一个')
 const links=[...url.matchAll(/https:\/\/[^\s，。；、<>【】「」“”]+/gi)]
 if(links.length>1)throw Error('检测到多个链接，请只保留本次邀请')
 if(links.length){
  d.url=links[0][0].replace(/[).,;\]】]+$/,'')
  const parsed=new URL(d.url)
  if(parsed.username||parsed.password||parsed.port)throw Error('请核对会议链接域名')
  const host=parsed.hostname
  const target={'meeting.tencent.com':'wemeet','meeting.qq.com':'wemeet','vc.feishu.cn':'feishu','meeting.dingtalk.com':'dingtalk'}[host]
  if(d.platform&&target!==d.platform)throw Error('平台与邀请链接不一致，请核对')
  const labeled=extractMeetingCode(url).code
  if(d.automatic&&target&&labeled&&validateMeetingCode(labeled).ok){
   d.platform=target
   d.url=validateMeetingCode(labeled).code
  }
 }
 else{
  const code=validateMeetingCode(url).ok?url:extractMeetingCode(url).code
  const result=validateMeetingCode(code)
  if(!result.ok)throw Error('没有识别到有效会议号或链接')
  if(!d.platform)d.platform=platforms.find(x=>url.includes(x.name.replace('会议','')))?.id||''
  if(!d.platform)throw Error('请选择会议平台')
  if(!d.automatic)throw Error('使用会议号时请勾选自动加入，或改用官方链接')
  d.url=result.code
 }
 return d
}
import {transcriptMatches,stepTranscriptMatch} from './transcriptFind.js'

const $ = id => document.getElementById(id)
const token = document.querySelector('meta[name=session]').content
const dialog = $('dialog')
let navigating=false
let state, page='hub', mid='', filter='全部', match=-1, refreshVersion=0
let noteDraft=null, recorder=null, timer=null, voiceFile=null, playbackUrl=null
const kinds=['待办','决议','关键信息','风险与未决']
const busy=m=>m && !['已整理','已中断'].includes(m.status)
const current=()=>state.meetings.find(m=>m.id===mid)
const escapeText=value=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]))
const button=(text,action,id='',css='')=>'<button type="button" class="'+css+'" data-action="'+action+'" data-id="'+escapeText(id)+'">'+escapeText(text)+'</button>'
const empty=text=>'<div class="empty">'+text+'</div>'
const heading=(title,sub,buttons='')=>'<header><div><h1>'+escapeText(title)+'</h1><small>'+escapeText(sub)+'</small></div><div class="row">'+buttons+'</div></header>'
const clock=n=>Math.floor(n/960000)+':'+String(Math.floor(n/16000)%60).padStart(2,'0')
function notify(message){
 clearTimeout(timer)
 const el=dialog.open?$('message'):$('toast')
 el.textContent=message
 el.hidden=false
 timer=setTimeout(()=>el.hidden=true,4800)
}
async function playStream(resp,ctx,player,out){
 const reader=resp.body.getReader()
 let next=0,tail=new Uint8Array(),last
 try{
  while(true){
   const {value,done}=await reader.read()
   if(done)break
   if(!player.isConnected||!player.dataset.active){await reader.cancel();return}
   const buf=new Uint8Array(value.length+tail.length)
   buf.set(tail);buf.set(value,tail.length)
   const size=Math.floor(buf.length/2)
   tail=buf.slice(2*size)
   if(!size)continue
   const audio=ctx.createBuffer(1,size,24000),view=new DataView(buf.buffer),samples=audio.getChannelData(0)
   for(let j=0;j<size;j++)samples[j]=view.getInt16(2*j,true)/32768
   const src=ctx.createBufferSource()
   src.buffer=audio;src.connect(ctx.destination)
   last=new Promise(resolve=>{src.onended=resolve})
   next=Math.max(next,ctx.currentTime+.04)
   src.start(next);next+=audio.duration
   out.textContent='正在流式播放…'
  }
  if(tail.length||!last)throw Error('试听音频不完整')
  await last
  out.textContent='试听完成，保存后生效。'
 }finally{reader.releaseLock()}
}
async function api(path,body){
 const options={headers:{'X-Session':token}}
 if(body){
  options.method='POST'
  if(body instanceof FormData)options.body=body
  else{
   options.body=JSON.stringify(body)
   options.headers['Content-Type']='application/json'
  }
 }
 const response=await fetch('/api/'+path,options)
 if(!response.ok)throw new Error((await response.json()).error||'请求失败')
 return response
}
async function json(path,body){return (await api(path,body)).json()}
function popup(title,content){
 dialog.classList.remove('bigMap30')
 dialog.innerHTML='<div class="row between"><h2>'+title+'</h2>'+button('关闭','close','','link')+'</div>'+content+'<p id="message" class="warn" role="status"></p>'
 if(!dialog.open)dialog.showModal()
}
let expandedItems=''
function listItems(items){
 const context=page==='meeting'?mid:'board-'+filter
 const limited=page==='meeting'||filter!=='已完成'&&filter!=='已忽略'
 const focus=items.filter(i=>i.focus!==false)
 const top=limited?focus.slice(0,page==='meeting'?14:15):items
 const more=items.length-top.length
 const open=expandedItems===context
 const toggle=more?button(open?'收起其他事项':'展开其余 '+more+' 条','expandItems',context,'soft'):''
 if(!open)items=top
 return toggle+items.map(i=>'<article><div class="row between"><span class="tag">'+i.kind+'</span><small>'+i.state+'</small></div><p>'+escapeText(i.text)+'</p>'+
 (i.progress?'<p class="tag">会议提及 · '+escapeText(i.progress)+'</p>':'')+(i.kind==='待办'?'<p class="muted">'+escapeText(i.owner||'负责人待定')+' · '+escapeText(i.due||'期限待定')+'</p>':'')+
 '<div class="row between">'+button(i.title+' ↗','source',i.id,'link')+(i.evidence?button(i.kind==='待办'?'期限变更 ↗':'更新依据 ↗','hit',i.m+':'+i.evidence,'link'):'')+'<div class="row">'+(i.kind==='待办'?button('任务轨迹','trail14',i.id,'link'):'')+button('编辑','edit',i.id)+
 (i.state==='待核对'?button('确认','confirm',i.id,'primary'):i.kind==='待办'&&i.state!=='已忽略'?button(i.state==='已完成'?'重新打开':'完成','done',i.id):'')+'</div></div></article>').join('')
}
function board(){
 const items=state.items.filter(i=>filter==='已忽略'?i.state==='已忽略':i.state!=='已忽略'&&(filter==='全部'||i.kind===filter||i.state===filter))
 return heading('工作台',state.meetings.length+' 场会议 · '+state.items.filter(i=>i.focus!==false&&i.state==='待核对').length+' 条重点待核对',button('导入会议','new','','primary'))+
 '<div class="row tabs">'+['全部',...kinds,'已完成','已忽略'].map(t=>button(t,'filter',t,filter===t?'selected':'')).join('')+'</div>'+
 signalView(4)+'<div class="split"><section>'+(listItems(items)||empty('暂无条目。新建会议后，提取结果会自动出现在这里。'))+'</section><section><h2>最近会议</h2>'+libraryCards(state.meetings.slice(0,5))+'</section></div>'
}
function libraryCards(list){
 return list.map(m=>'<article><div class="row between"><small>'+m.created+'</small><span class="tag">'+m.status+'</span></div><h2>'+escapeText(m.title)+'</h2><div class="row between"><small>'+state.items.filter(i=>i.m===m.id&&i.state!=='已忽略').length+' 条提取结果</small>'+button('打开会议 →','meeting',m.id,'link')+'</div></article>').join('')||empty('还没有会议')
}
function callProgress(){
 const c=state.connection
 if(!c)return ['准备中','录制中','已暂停'].includes(current()?.status)?state.joinStatus||'':''
 if(c.phase==='pending')return '已开始手动录音 · 等待确认会中信号后关联断线保护'
 if(c.closing)return '会议窗口已退出 · 已暂停采集 · '+c.remaining+' 秒后自动结束，通话恢复后继续'
 if(c.phase==='gap')return '通话信号中断 · 录音已暂停 · 还可等待 '+c.remaining+' 秒'+(state.recording?.manualHold?' · 恢复连接后仍需手动继续':' · 重连后接续当前记录')
 return state.recording?.manualHold?'通话已关联 · 已手动暂停':'通话已关联 · 断线后自动接续当前记录'
}
function meeting(){
 const m=current()
 if(!m)return empty('未找到会议')
 return '<div id="meeting-header"></div>'+
 (state.recordOnly&&['录制中','已暂停'].includes(m.status)?'<p class="warn" role="status">仅录音 · 实时转写不可用。结束后配置云端或本地转写，再点「继续转写」。</p>':'')+
 (['已中断','已整理','复核中'].includes(m.status)?'<div class="row">'+button('非流式复核与中文可读稿','review12',m.id,'soft')+button('提取说话人声纹','groupVoice','','soft')+'</div>':'')+
 (m.status==='已中断'?button('配置转写服务','speechSettings','','soft'):'')+
 (m.error&&!(state.connection&&['通话信号中断，等待重连','通话恢复，仍保留手动暂停'].includes(m.error))?'<p class="warn">'+escapeText(m.error)+'</p>':'')+
 '<div id="pulse11" role="status"></div><div id="reviewInfo"></div><div id="signalNotice"></div><div id="answerTip" aria-live="polite"></div><small id="joinStatus" data-phase="'+(state.connection?.phase||'')+'">'+escapeText(callProgress())+'</small><div id="levels"></div><div id="insights12" class="row"></div><div class="row tabs">'+[['transcript','逐字稿'],['report','纪要'],['questions','问答'],['private','笔记'],['actions','事项']].map(([k,v])=>button(v,'pane',k)).join('')+'</div><section data-pane="transcript">'+
 (['准备中','录制中','已暂停'].includes(m.status)?'<article><textarea id="manual" placeholder="补充会议发言，例如 周宁：我明天提交报告。">'+escapeText(roomDraft)+'</textarea>'+button('添加发言','append')+'</article>':'')+
 '<div class="row"><h2>会议原文</h2>'+button('会中提问','ask')+button('最近三句','recent')+'</div>'+
 '<div class="row"><label class="grow"><input id="find" placeholder="在逐字稿中查找"></label>'+button('下一处','find')+'</div><div id="partial" aria-live="polite"></div><div class="row range13"></div><div id="lines"></div><div class="row range13"></div></section>'+
 '<div id="agentPanel">'+roomPanel()+'</div><div data-pane="private" class="panel"><h2>私人笔记</h2><textarea id="note" placeholder="仅保存到本机，不进入纪要">'+escapeText(noteDraft??m.note)+'</textarea><div class="row">'+button('保存笔记','note')+button('语音输入','dictate')+'</div></div>'+
 '<section data-pane="actions"><h2>会议助手 · 自动提取</h2><div id="insights"></div></section>'
}
const rangeLength=120
let rangeAnchor=null
function drawTranscript(){
 const size=state.lines.length,live=busy(current())
 let start=rangeAnchor===null?-1:state.lines.findIndex(l=>l.id===rangeAnchor)
 if(start<0)start=live?Math.max(0,size-rangeLength):0
 const end=Math.min(size,start+rangeLength)
 const controls=size<=rangeLength?'':[
  start?button('较早发言','range13',Math.max(0,start-rangeLength)):'',
  '<small>第 '+(start+1)+'–'+end+' 条，共 '+size+' 条</small>',
  end<size?button('后续发言','range13',end):'',
  end<size?button('最新发言','range13','last','soft'):''
 ].join('')
 document.querySelectorAll('.range13').forEach(node=>{node.innerHTML=controls;node.hidden=!controls})
 meetingView(state,current(),live,state.lines.slice(start,end))
}
function updateMeeting(){
 showPane(pane)
 drawTranscript()
 $('insights').innerHTML=listItems(state.items.filter(i=>i.m===mid&&i.state!=='已忽略'))||empty('暂未发现明确的事项')
 renderLevels()
}
function renderLevels(){
 if(!$('levels'))return
 $('levels').innerHTML=Object.entries(state.levels).map(([key,val])=>{
  const m=state.meters?.[key]
  const hint=!m?'':m.dbfs<=-95?'静音':m.dbfs+' dBFS'+(m.clip?' · 可能削波，请降低音量':m.dbfs<-45?' · 若正在讲话，请提高音量':'')
  return '<small>'+(key==='mic'?'麦克风':'系统声')+' <progress max="100" value="'+val+'"></progress> '+escapeText(hint+' '+(state.streamStatus?.[key]||''))+'　</small>'
 }).join('')
}
function voiceActions(meeting=false){
 const ready=state.speakerReady,enabled=state.settings.diarize
 const hint=ready?(enabled?'多人识别已开启':'多人识别已关闭，可在语音转写设置中开启'):'需要安装「声纹与分离」组件'
 const audio=meeting&&state.lines.some(l=>l.track!=='text')
 return '<article class="voiceActions"><div><strong>声纹识别</strong>　<small>'+state.voices.length+' 份样本 · '+hint+'</small></div><div class="row">'+
 (!ready?button('安装声纹组件','voiceModels','','primary'):'')+
 button('录制或上传声纹','enroll','',ready?'primary':'soft')+button('比对声音','compare')+
 (meeting?button('查看声纹库','voiceLibrary'):'')+
 (meeting&&!busy(current())?button('按说话人提取声纹','groupVoice','','primary'):'')+
 (audio&&!busy(current())?button('从本场发言保存','voiceLines','','soft'):'')+
 (audio&&current().status==='已整理'&&state.voices.length?button('重识别本场','rematch'):'')+
 '</div>'+(meeting&&busy(current())?'<small>录音结束后，可从逐字稿提取单人发言。会中请勿朗读注册台词。</small>':'')+'</article>'
}
function voicePage(){
 return heading('语音与声纹','按住快捷键说话，松开预览。Esc 取消，不会直接发送。',button('快捷键设置','voicePrefs'))+
 voiceActions()+
 '<section class="voiceDesk"><div class="voiceHero"><div><small>全局语音 · '+(state.settings.hotkeys?escapeText(state.hotkeyStatus||'已开启'):'未开启快捷键')+'</small><h2>把想法说成笔记</h2><p>先试一次听写，核对后再保存。</p>'+button('试用听写','tryVoice','','primary')+'</div><div class="waveCapsule" aria-hidden="true">'+Array.from({length:19},(_,i)=>'<i style="height:'+(8+Math.round(Math.abs(Math.sin(i*2))*24))+'px;animation-delay:-'+i*73+'ms"></i>').join('')+'</div></div>'+
 '<div class="modeKeys">'+[['听写','空格','在任意输入框说话，预览并写回'],['提问','Q','结合唯一准备中或暂停的会议追问'],['改写','E','先选中文字，再说修改要求']].map(([name,key,desc])=>'<article><strong>'+name+'</strong><kbd>Ctrl + Alt + '+key+'</kbd><p>'+desc+'</p></article>').join('')+'</div></section>'+
 heading('已保存的声纹','本机 CAM++ · 192 维 · Windows 账户加密')+
 '<p class="muted">可录制、上传单人音频或从已结束的会议中提取。建议使用 8–20 秒清晰语音。名单显示声纹样本，删除后停止用于后续匹配。</p><div class="grid">'+
 (state.voices.map(v=>'<article><h2>'+escapeText(v.name)+'</h2><div class="row between"><small>'+v.created+'</small>'+button('删除声纹','removeVoice',v.id,'danger')+'</div></article>').join('')||empty('尚未注册声纹'))+'</div>'
}
function calendarPage(){
 return heading('会议日程','使用电脑本地时间 · 保持本地服务运行')+
 '<div class="split"><section class="panel"><h2>定时打开邀请链接</h2><form id="schedule"><label>标题<input name="title"></label><label>打开时间<input name="due" type="datetime-local" step="1"></label>'+inviteFields(true)+''+check('automatic','到点尝试自动加入（需登录）',false)+'</form>'+
 '<p class="muted">保持助手运行。官方链接可直接打开。纯会议号请勾选自动加入，需安装对应客户端。默认仅在麦克风和摄像头均关闭时点击，登录、放行及录音需另行确认。</p>'+button('添加日程','schedule','','primary')+'</section><section id="events"></section></div>'
}
let calendarChecked=0,calendarRevision=0
async function updateCalendar(data){
 calendarChecked=Date.now()
 const revision=++calendarRevision
 const result=await json('calendar',data)
 if(revision!==calendarRevision)return
 if(!['calendar','hub'].includes(page))return
 calendarView(result,data?.due||agendaTarget)
 agendaTarget=undefined
}
let editingNote=null, dirty=false, roomDraft='', askDraft=''
const option=(value,title,selected)=>'<option value="'+escapeText(value)+'" '+(String(value)===String(selected)?'selected':'')+'>'+escapeText(title)+'</option>'
const check=(key,label,enabled)=>'<label class="check"><input type="checkbox" name="'+key+'" '+(enabled?'checked':'')+'> '+label+'</label>'
let floating=null
async function pinMinutes(){
 if(floating&&!floating.closed){floating.focus();return}
 if(window.chrome?.webview){
  const mini=document.createElement('aside')
  mini.className='mini nativeMini'
  document.body.appendChild(mini)
  document.body.classList.add('nativePinned')
  const pin=floating={document:{body:mini},focus:()=>window.focus(),close(){
   window.chrome.webview.postMessage('restore')
   pin.closed=true;mini.remove();document.body.classList.remove('nativePinned')
  }}
  mini.addEventListener('click',e=>{
   const b=e.target.closest('button')
   if(b){pin.close();act(b.dataset.action,b.dataset.id,b).catch(err=>notify(err.message))}
  })
  window.chrome.webview.postMessage('mini')
  paintPin()
  return
 }
 floating=await window.documentPictureInPicture.requestWindow({width:440,height:390})
 const doc=floating.document
 const css=doc.createElement('link')
 css.rel='stylesheet';css.href=new URL('/ui.css',location.href).href
 doc.head.appendChild(css)
 const theme=css.cloneNode();theme.href=new URL('/desk.css',location.href).href;doc.head.appendChild(theme)
 doc.body.className='mini'+(document.body.classList.contains('day')?' day':'')
 doc.documentElement.style.setProperty('--size',getComputedStyle(document.documentElement).getPropertyValue('--size'))
 doc.body.addEventListener('click',async e=>{
  const b=e.target.closest('button')
  if(!b)return
  floating.close()
  window.focus()
  try{await act(b.dataset.action,b.dataset.id,b)}catch(error){notify(error.message)}
 })
 paintPin()
}
function paintPin(){
 if(!floating||floating.closed)return
 const m=state.meetings.find(x=>['录制中','已暂停'].includes(x.status))||current()||state.meetings[0]
 const report=state.reports.find(r=>r.mid===m?.id)
 const facts=state.items.filter(i=>i.m===m?.id&&i.state!=='已忽略')
 const recent=m?.id===mid?state.lines.slice(-2).map(l=>l.text).join(' '):''
 const live=Object.values(state.partial||{}).filter(Boolean).join(' ')
 const content=(m?.id===mid&&busy(m)&&(recent||live)?(recent+' '+live):'')||report?.body||facts.slice(0,5).map(i=>i.kind+' · '+i.text).join('\n')||recent
 floating.document.body.innerHTML='<small>回声　/　会议纪要</small><h2>'+escapeText(m?.title||'还没有会议')+'</h2><small>'+escapeText(m?.id===mid&&state.connection?callProgress():report?.phase||m?.status)+'</small><p class="text">'+escapeText(content||'开始会议后在这里查看最新内容。')+'</p>'+(m?button('打开会议','meeting',m.id,'primary'):button('线下会议','offline','','primary'))
}

let pane='transcript'
let openAnswer='',dismissedAnswer=''
function answerView(){
 const dest=$('answerTip')
 if(!dest)return
 const reply=state.suggestions?.[0]
 const key=reply&&mid+':'+reply.line
 const show=reply&&pane==='transcript'&&busy(current())&&!state.paused&&key!==dismissedAnswer
 const revision=show?JSON.stringify([key,openAnswer===key,reply]):''
 if(dest.dataset.revision===revision)return
 dest.dataset.revision=revision
 dest.innerHTML=show?'<div class="row answerHead15"><strong>会议 Agent</strong><span>'+escapeText([reply.speaker,reply.text].filter(Boolean).join(' · '))+'</span>'+
    button(openAnswer===key?'收起':reply.mode==='冲突'?'核对冲突':reply.mode==='待核对'?'待核对':'查看建议','expandAnswer',key,'soft')+
    button('忽略','dismissAnswer',key,'link')+'</div>'+(openAnswer===key?replyCard(reply,mid):''):''
}
function showPane(name){
 pane=name
 answerView()
 document.querySelectorAll('[data-pane]').forEach(x=>x.hidden=x.dataset.pane!==pane)
 document.querySelectorAll('[data-action=pane]').forEach(x=>x.classList.toggle('selected',x.dataset.id===pane))
}
function outline18(title,body,editor){
 const branches=[]
 for(const raw of body.split(/\n+/)){
  const text=raw.trim()
  if(!text||/^[-|: ]+$/.test(text))continue
  const label=text.match(/^(?:#{1,6}\s+|【|\*\*)(.*?)(?:】|\*\*)?$/)
  if(label){branches.push({name:label[1],items:[]});continue}
  if(!branches.length||branches.at(-1).items.length>=8)branches.push({name:'段落 '+(branches.length+1),items:[]})
  branches.at(-1).items.push(text)
 }
 if(!branches.length)return notify('写入内容后即可生成导图')
 popup('思维导图',button('放大 / 还原','expandMap30')+(page==='meeting'?button('章节与要点','chapters30'):'')+'<section class="branchMap"><strong>'+escapeText(title)+'</strong>'+branches.map((b,i)=>'<details '+(i<3?'open':'')+'><summary>'+escapeText(b.name)+'</summary>'+b.items.map(x=>'<p>'+escapeText(x)+'</p>').join('')+'</details>').join('')+'</section>')
}
function noteConnections(note){
 if(!note)return ''
 const links=state.notes.filter(n=>n.id!==note.id&&(note.body.includes('[['+n.title+']]')||(note.title&&n.body.includes('[['+note.title+']]'))))
 const tags=[...new Set(note.body.match(/(?:^|\s)#[\p{L}\p{N}_-]+/gu)?.map(x=>x.trim()))]
 const videos=[...new Set(Array.from(note.body.matchAll(/回声来源 · ([a-f0-9]{32}|demo)\b/g),m=>m[1]))]
 const cues=[]
 for(const section of note.body.split('回声来源 · ').slice(1)){
  const key=section.match(/^([a-f0-9]{32}|demo)\b/)?.[1]
  if(key)for(const match of section.matchAll(/^\[(\d{2,}:\d\d(?::\d\d)?)\]/gm)){
   const seconds=match[1].split(':').reduce((t,n)=>t*60+Number(n),0)
   cues.push(button(match[1],'cue18',key+'|'+seconds,'link'))
  }
 }
 const meetingLinks=state.meetings.filter(m=>m.id===note.meeting||note.body.includes('回声会议 · '+m.id)).map(m=>button('会议 · '+m.title,'meeting',m.id,'link')).join('')
 return meetingLinks+cues.join('')+videos.map((key,i)=>button('回到视频 '+(i+1),'sourceVideo',key,'link')).join('')+
 tags.map(t=>button(t,'noteTag',t,'link')).join('')+
 links.map(n=>button('关联 · '+n.title,'openNote',n.id,'link')).join('')
}
function notePage(){
 const note=editingNote
 return heading('笔记',state.settings.minimal?'':'私人笔记 · 本机存储',button('知识库','knowledge12','','soft')+button('视频摘录','video','','soft')+button('导入文档','readOffice','','soft')+button('新建笔记','newNote','','primary'))+
 '<div id="nbHost"></div><div class="noteGrid"><section><input id="noteFilter" placeholder="搜索笔记"><div id="noteList">'+noteList('')+'</div></section><section class="panel">'+
 (note?'<form id="editor"><input name="title" id="noteTitle" placeholder="笔记标题" value="'+escapeText(note.title)+'"><label>关联会议<select name="meeting">'+option('','独立笔记',note.meeting)+state.meetings.map(m=>option(m.id,m.title,note.meeting)).join('')+'</select></label><div id="nbTools" class="nb"></div><textarea id="note" name="body" placeholder="写下重点，或使用语音输入…">'+escapeText(note.body)+'</textarea></form><div class="row">'+button('保存笔记','saveNote','','primary')+button('笔记导图','noteMap18')+button('预览与导出','showOffice')+button('版本历史','versions')+button('语音输入','dictate')+button('选区问答与修改','noteBot12','','soft')+button('润色','polish')+button(state.shared?.includes(note.id)?'移出知识库':'加入知识库','share12')+(note.id?button('删除','removeNote','','danger'):'')+'</div><small id="saved">'+(note.updated?'更新于 '+note.updated:'')+'</small><div id="noteConnections">'+noteConnections(note)+'</div>':empty('选择或新建一条笔记'))+'</section></div>'
}
let noteRange12=null
function noteList(q){
 const list=state.notes.filter(n=>(n.title+n.body).includes(q))
 const attached=state.meetings.filter(m=>m.note&&(m.title+m.note).includes(q))
 return list.map(n=>'<button class="noteCard18 '+(editingNote?.id===n.id?'selected':'')+'" data-action="openNote" data-id="'+Number(n.id)+'"><small>'+(n.meeting?'会议':n.body.includes('回声来源 · ')?'视频摘录':'笔记')+'　'+escapeText(n.updated.slice(5,16))+'</small><strong>'+escapeText(n.title)+'</strong><span>'+escapeText(n.body.replace(/[#*]/g,'').trim().slice(0,84))+'</span></button>').join('')+
 attached.map(m=>button('会议笔记 · '+m.title,'privateNote',m.id)).join('')
}
let noteSaving=null,autoNoteTimer
async function saveNote(){
 clearTimeout(autoNoteTimer)
 if(noteSaving){await noteSaving;if(dirty)return saveNote();return}
 noteSaving=saveSnapshot()
 try{await noteSaving}finally{noteSaving=null}
}
async function saveSnapshot(){
 if(!$('editor')||!dirty)return
 const form=$('editor')
 const note={...editingNote,...Object.fromEntries(new FormData(form))}
 const saved=await json('notes',note)
 if(!form.isConnected)return
 editingNote=saved
 dirty=['body','meeting','title'].some(k=>form.elements[k].value!==note[k])
 $('note').dispatchEvent(new Event('saved'))
 state.notes=[saved,...state.notes.filter(x=>x.id!==saved.id)]
 $('noteList').innerHTML=noteList('')
 $('noteConnections').innerHTML=noteConnections(saved)
 $('saved').textContent='已保存 · '+saved.updated
}
function settingsPage(){
 const c=state.settings
 const input=(label,key,type='text')=>'<label>'+label+'<input name="'+key+'" type="'+type+'" value="'+escapeText(c[key])+'"></label>'
 return heading('设置','模型、音频设备与自动化',button('测试语言模型','testConfig')+button('保存设置','saveConfig','','primary'))+
 '<div id="choices28"></div><div class="configTabs">'+['语言模型','语音转写','本地模型库','自动化与快捷键'].map((v,i)=>button(v,'configTab',[0,1,3,2][i])).join('')+'</div><p id="connection" role="status"></p><form id="config"><section class="config20" data-tab="0"><article><h2>语言模型</h2><p class="muted">负责整理纪要、提取信息和问答。语音识别请在「语音转写」单独设置。</p><label>服务商<select id="provider" name="provider">'+[['bundled','本地 · Qwen2.5 1.5B（需另装）'],['ollama','Ollama'],['ali','阿里云 · 百炼'],['volcano','火山引擎 · 方舟'],['arkplan','火山方舟 · Agent Plan'],['deepseek','DeepSeek'],['openai','OpenAI'],['anthropic','Anthropic · Claude'],['compatible','自定义服务'],['rules','仅本地规则']].map(([k,v])=>option(k,v,c.provider)).join('')+'</select></label><div id="custom"><label id="protocolBox">接口协议<select name="protocol"></select></label>'+input('接口地址','endpoint')+input('模型名称','model')+button('探测可用模型','probeModels','','soft')+'<select id="availableModels" aria-label="可用模型" hidden></select>'+'<div id="secret"><label>API Key<input name="key" type="password" autocomplete="off" placeholder="'+(c.hasKey?'已加密保存，留空保留':'可选')+'"></label>'+check('clearKey','清除已保存密钥',false)+'</div><small>使用远程模型时，相关会议文本和问题将发送至上方服务。探测模型仅请求目录。</small></div><p class="muted" id="modelHint"></p>'+check('semantic','Agent 对新增定稿转写进行语义补充，发送原话和说话人至所选模型，仅生成待核对建议',c.semantic)+'<p class="muted">'+escapeText(state.modelStatus||'')+'</p><details><summary>检查本机运行环境</summary><div id="inventory">检查中…</div></details></article>'+
 '<aside><h3>在本机运行</h3><p>录音无需安装模型。下载语言模型后，在模型库点击选用并保存。</p>'+button('管理本地模型','configTab',3,'soft')+'</aside></section><section data-tab="3" hidden class="library20"><article id="packs12"></article><article><h2>语言模型 · Ollama</h2><div id="llm-store"></div></article><div id="catalog"></div></section><section class="grid" data-tab="2" hidden><article><h2>自主 Agent</h2>'+check('agent','会中建议与会后自动整理',c.agent)+'<fieldset class="review30"><legend>Agent 自动审核</legend>'+check('suggestOnly','仅建议 · 暂停下方三项自动操作',c.suggestOnly)+check('autoProgress','关联已有任务进度',c.autoProgress)+check('agendaCapture','时间明确且无冲突时记入日历并到点提醒，不自动入会',c.agendaCapture)+check('autoTasks','自动确认明确的本人承诺',c.autoTasks)+'<small>仅处理有发言人、明确说出「我负责」等承诺的新增待办。含条件、疑问和转交的内容留待核对。可在联动记录撤销。</small></fieldset>'+check('planModel','允许模型规划会后和手动任务，发送目标、标题、近期原话和工具命中数。规划步骤不发送历史与文档原文',c.planModel)+check('styleLocal','从本机麦克风发言学习常用开场语，仅用于回复草稿',c.styleLocal)+check('knowledge','新纪要归入本地知识库，允许关联检索',c.knowledge)+check('predict','输入时显示本地预测建议',c.predict)+check('archive','自动存入关联笔记，保留人工修改',c.archive)+input('跟进目标','goal')+check('recall','自动关联历史会议',c.recall)+check('contextCloud','会后向所选模型提供相关历史、记忆及知识库片段',c.contextCloud)+'<label>纪要结构<select name="format">'+[['standard','通用纪要'],['project','项目进展'],['actions','行动项清单'],['custom','自定义章节']].map(([v,label])=>option(v,label,c.format)).join('')+'</select></label><label>纪要模板 · Markdown<textarea maxlength="1800" rows="5" name="template" placeholder="自定义时，使用 ## 决策、## 任务、## 风险 等独立标题。">'+escapeText(c.template||'')+'</textarea></label><div class="row"><button type="button" data-action="useProject18">填入项目跟进模板</button><button type="button" class="soft" data-action="preview18">用示例会议预览</button></div><small>自定义每行输入 ## 标题，最多 16 节。识别行动项、决策、风险、进展、历史等主题。其他标题按关键词查找。会后按议题生成书面摘要，复核来源、责任人与时间。归属不明的字段留待核对。</small>'+'<small>识别出的待办与关键内容自动进入工作台，外发前请核对。</small></article>'+
 '<article><h2>全局语音输入</h2>'+check('hotkeys','启用 Windows 全局快捷键',c.hotkeys)+'<p class="muted">Ctrl + Alt + 空格　听写<br>Ctrl + Alt + Q　提问（唯一准备中或暂停的会议会关联问答）<br>Ctrl + Alt + E　改写所选文字</p><small>录制时请先暂停并在会议端静音。松开快捷键后可编辑、存为本地笔记或确认写回。</small><small id="keyStatus">'+escapeText(state.hotkeyStatus||'')+'</small></article></section><section data-tab="1" hidden class="config20"><article><h2>会议语音转写</h2>'+check('farGain','远场弱音增强 · 本地中文模型 / WSS',c.farGain)+'<small>适合远距离收音、漏字较多的场景。可能放大噪声，近讲或清晰通话建议关闭。仅作用于识别副本，原录音不变。</small><label>转写服务<select id="audioService">'+[['local','本地识别'],['aliyun','阿里百炼 · Paraformer WSS'],['volc','火山引擎 · 标准 WSS'],['volcplan','火山 · Agent Plan WSS'],['openai','OpenAI · Audio Transcriptions'],['custom','自定义 · 兼容 Audio Transcriptions']].map(([k,t])=>option(k,t,!c.cloudAudio?'local':c.audioURL.startsWith('wss://openspeech.bytedance.com/')?(c.audioURL.includes('/plan/')?'volcplan':'volc'):c.audioURL.startsWith('wss://')?'aliyun':c.audioURL==='https://api.openai.com/v1/audio/transcriptions'?'openai':'custom')).join('')+'</select></label><input type="checkbox" hidden name="cloudAudio" '+(c.cloudAudio?'checked':'')+'><div id="audioRemote" '+(c.cloudAudio?'':'hidden')+'>'+input('完整接口地址 · HTTPS 或百炼、火山 WSS','audioURL')+input('转写模型 / 火山资源 ID','audioModel')+input('火山双密钥 App ID · 其他留空','audioAppId')+'<label>语音密钥<input type="password" name="audioToken" autocomplete="off" placeholder="同地址留空保留；关闭云转写即删除"></label>'+check('audioConsent','允许发送会议音频，包括自动录制、导入及补转',c.audioConsent)+'<small>已内置断句，无需下载本地语音包。WSS 连续发送音轨，HTTPS 按段上传。测试仅发送一秒静音。</small>'+check('cloudDictation','全局听写、提问与改写使用云转写',c.cloudDictation)+check('cloudReview','会后上传完整音轨复核 · 需开启散会后自动重转',c.cloudReview)+'<small>阿里百炼使用临时存储，火山标准版需极速识别权限，按 20 分钟切分。声纹在本机匹配。</small><label>百炼非流式模型<select name="fileModel">'+option('paraformer-v2','Paraformer v2',c.fileModel)+option('fun-asr','Fun-ASR',c.fileModel)+'</select></label>'+'<label>试音文件 · 可选，点击测试时发送给当前服务<input id="probeClip" type="file" accept=".wav"></label>'+button('测试语音接口','audioTest','','soft')+'<p class="speechBubble" role="status" aria-live="polite" id="audioResult"></p></div><h2>语音合成 · TTS</h2><label>代答声音<select id="ttsService">'+[['local','本地 · 本人授权拟声'],['aliyun','阿里百炼 · CosyVoice WSS'],['volc','火山引擎 · 标准 WSS'],['volcplan','火山 · Agent Plan WSS'],['openai','OpenAI · Speech'],['custom','自定义 · 兼容 Audio Speech']].map(([k,t])=>option(k,t,!c.cloudTTS?'local':c.ttsURL.startsWith('wss://openspeech.bytedance.com/')?(c.ttsURL.includes('/plan/')?'volcplan':'volc'):c.ttsURL.startsWith('wss://')?'aliyun':c.ttsURL==='https://api.openai.com/v1/audio/speech'?'openai':'custom')).join('')+'</select></label><input type="checkbox" hidden name="cloudTTS" '+(c.cloudTTS?'checked':'')+'><div id="ttsRemote" '+(c.cloudTTS?'':'hidden')+'>'+input('合成接口地址','ttsURL')+input('合成模型 / 火山资源 ID','ttsModel')+input('火山双密钥 App ID · 其他留空','ttsAppId')+input('服务商音色 ID','ttsVoice')+'<label>合成密钥<input type="password" name="ttsToken" autocomplete="off" placeholder="同地址留空保留，切回本地即删除"></label><small>合成会发送回复文字。云转写开启且缺少 SenseVoice 时，代答回听会发送合成音频到转写服务。测试仅发送固定短句，WSS 试听会直接播放。</small>'+button('合成试听','ttsTest','','soft')+'<audio id="ttsSample" controls hidden></audio><p role="status" id="ttsResult"></p></div><div id="model-center"></div>'+button('下载语音模型','configTab',3,'link')+'</article><article><h2>设备与声纹</h2>'+button('录制、保存与比对声纹','voiceHub','','soft')+'<label>识别语言（Paraformer 固定中文）<select name="language">'+['auto','zh','en','ja','ko','yue'].map((key,i)=>option(key,['自动检测','普通话','英语','日语','韩语','粤语'][i],c.language)).join('')+'</select></label><div id="audioConfig"></div>'+check('diarize','启用多人分离 · Pyannote + CAM++',c.diarize)+check('reviewAudio','散会后非流式转写全部音轨，再生成纪要',c.reviewAudio)+check('readingCopy','Agent 另生成中文可读稿 · 使用当前文本模型，可能产生额外费用',c.readingCopy)+'<label>会后复核模型<select id="reviewAsr" name="reviewAsr">'+option('','跟随本地会议模型',c.reviewAsr)+(c.reviewAsr?option(c.reviewAsr,c.reviewAsr,c.reviewAsr):'')+'</select></label>'+input('声纹匹配阈值（0.25–0.95）','threshold')+'<label>术语纠正 · 每行一组<textarea name="dictionary" placeholder="错误词=正确词">'+escapeText(c.dictionary)+'</textarea></label></article></section></form>'
}
let configTab='0'
function switchConfig(id){
 configTab=String(id)
 document.querySelectorAll('#config [data-tab]').forEach(x=>x.hidden=x.dataset.tab!==configTab)
 document.querySelectorAll('.configTabs button').forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.id===configTab)))
 document.querySelector('[data-action=testConfig]').hidden=configTab!=='0'
}
function providerChanged(){
 $('availableModels').hidden=true
 const v=$('provider').value
 $('custom').hidden=['rules','bundled'].includes(v)
 const f=$('config').elements
 const preset={arkplan:'https://ark.cn-beijing.volces.com/api/plan/v3',openai:'https://api.openai.com/v1',deepseek:'https://api.deepseek.com',anthropic:'https://api.anthropic.com/v1',ali:'https://dashscope.aliyuncs.com/compatible-mode/v1',volcano:'https://ark.cn-beijing.volces.com/api/v3'}
 const protocols={chat:'OpenAI Chat Completions',responses:'OpenAI Responses',anthropic:'Anthropic Messages'}
 const modes=({compatible:Object.keys(protocols),openai:['responses','chat'],anthropic:['anthropic']})[v]||['chat']
 f.protocol.innerHTML=modes.map(k=>option(k,protocols[k],v===state.settings.provider?state.settings.protocol:modes[0])).join('')
 $('protocolBox').hidden=v==='ollama'
 f.contextCloud.checked=v===state.settings.provider&&!!state.settings.contextCloud
 f.planModel.checked=v===state.settings.provider&&!!state.settings.planModel
 f.semantic.disabled=v==='rules'
 f.semantic.checked=v===state.settings.provider&&!!state.settings.semantic
 $('secret').hidden=v==='ollama'
 f.endpoint.readOnly=Boolean(preset[v])
 f.endpoint.value=v===state.settings.provider?state.settings.endpoint:preset[v]||(v==='ollama'?'http://127.0.0.1:11434':'')
 f.model.value=v===state.settings.provider?state.settings.model:v==='ali'?'qwen-plus':v==='arkplan'?'ark-code-latest':''
 f.key.value=''
 f.key.placeholder=v===state.settings.provider&&state.settings.hasKey?'已加密保存，留空保留':'填写当前服务密钥'
 $('modelHint').textContent=({arkplan:'使用 Agent Plan 专属密钥 · 默认 ark-code-latest，服务未开放列表时可手填',deepseek:'填写账户可用的模型 ID',openai:'可切换 Responses 与 Chat 接口',anthropic:'Messages 接口 · 填写 Claude 模型 ID',ali:'北京地域 · 百炼 API Key',volcano:'北京地域 · 填写模型 ID 或推理接入点 ID',rules:'保留转写、规则提取与原文检索。',bundled:'本机运行 · 首次推理需加载模型。',ollama:'例如 http://127.0.0.1:11434',compatible:'可填基础地址或完整协议路径。密钥由 Windows 加密。'})[v]
}
function devicesView(devices){
 const c=state.settings
 return [['mic','麦克风'],['system','系统回放']].map(([key,title])=>{
  const choices=devices.filter(d=>d.loop===(key==='system'))
  return '<label>'+title+'<select name="'+key+'">'+option('default',choices.length?'跟随系统默认':'跟随系统默认 · 等待设备',c[key])+option('','关闭',c[key])+choices.map(d=>option(d.id,d.name,c[key])).join('')+'</select></label>'
 }).join('')
}
async function saveConfig(test){
 const form=$('config')
 const data=Object.fromEntries(new FormData(form))
 for(const x of form.querySelectorAll('input[type=checkbox]'))data[x.name]=x.checked
 $('connection').textContent=test?'正在测试连接…':'正在保存…'
 try{
  const result=await json('settings/'+(test?'test':'save'),data)
  if(!test){await refresh();setTimeout(async()=>{if(page==='settings'){const info=await json('state');if($('keyStatus'))$('keyStatus').textContent=info.hotkeyStatus}},1500)}
  if($('connection'))$('connection').textContent=result.message
 }catch(e){if($('connection'))$('connection').textContent=e.message}
}
function signalView(limit=3){
 const seen=new Set()
 const cards=(state.signals||[]).filter(s=>{
  if(s.kind!=='任务进度'||!s.target)return true
  if(seen.has(s.target))return false
  seen.add(s.target);return true
 })
 if(!cards.length)return ''
 return '<section class="routing12"><div class="row between"><strong>会议联动</strong>'+button('查看全部 · '+cards.length,'allSignals','','link')+'</div>'+cards.slice(0,limit).map(s=>'<div class="row"><small class="tag">'+escapeText(s.kind)+'</small><span class="fill11">'+escapeText(s.label)+'</span>'+button(s.kind==='任务调整'?'核对调整':s.kind==='已调整任务'?'查看轨迹':s.note?'打开原文':s.value?.replace('T',' ').slice(0,16)||'核对','signal',s.id,'soft')+'</div>').join('')+'</section>'
}
function roomPanel(){
 const m=current()
 const report=state.reports.find(r=>r.mid===mid)
 const linked=state.notes.filter(n=>n.meeting===mid)
 const tasks=state.items.filter(i=>i.focus!==false&&i.m===mid&&i.kind==='待办'&&i.state==='待核对')
 const liveFacts=state.items.filter(i=>i.focus!==false&&i.m===mid&&!['已完成','已忽略'].includes(i.state))
 const brief=['决议','风险与未决','待办','关键信息'].map(kind=>{
  const entries=liveFacts.filter(x=>x.kind===kind)
  if(!entries.length)return ''
  return '<h3>'+kind+' · '+entries.length+'</h3>'+entries.slice(0,4).map(i=>'<p>'+escapeText([i.owner,i.text,i.due].filter(Boolean).join(' · '))+' '+button('原文 ↗','locate',i.line,'link')+'</p>').join('')
 }).join('')
 const latest=state.suggestions?.[0]
 const missing=tasks.filter(t=>!t.due||!t.owner)
 const prompts=state.settings.minimal?'':missing.slice(0,3).map(i=>'<p>'+escapeText(i.text)+'<br><small>待补充 '+[!i.owner?'负责人':'',!i.due?'期限':''].filter(Boolean).join('、')+'</small> '+button('补充','edit',i.id,'link')+button('核对上下文','checkContext',i.id,'link')+'</p>').join('')
 return '<div data-pane="report" class="panel agent"><div class="row between"><h2>会议 Agent</h2>'+button("代答与建议","coLive",mid,"soft")+button(state.paused?'恢复整理':'暂停整理','agentControl','','link')+'</div><p class="muted">'+escapeText(state.settings.goal)+'</p>'+
 (report?.phase.includes('失败')?'<p role="alert" class="warn">'+escapeText(report.phase)+' · 请检查文本模型设置后重新整理。</p>':'')+
 (state.paused?'已暂停自动整理':prompts)+
 signalView()+ (latest&&!state.paused?replyCard(latest,mid):'')+
 (!state.paused&&state.settings.agent&&!report&&brief?'<div class="brief">'+brief+'</div>':'')+
 (state.followups?.length?'<h3>同主题或同负责人 · 上次未完成</h3>'+state.followups.map(i=>'<p>'+escapeText([i.owner,i.text,i.due].filter(Boolean).join(' · '))+button('查看来源','hit',i.m+':'+i.line,'link')+'</p>').join(''):'')+
 (report?'<div class="text summary">'+escapeText(report.body)+'</div>':'')+
 '<div class="row">'+(m.status==='已整理'?button(report?'重新整理':'生成纪要','runAgent'):'')+(report?.phase==='已整理'?(report.nid?button('打开纪要笔记','openNote',report.nid):button('存为笔记','reportNote'))+button('纪要导图','meetingMap18')+button('章节与要点','chapters30')+button('导出纪要','showOffice',mid)+button('朗读','speak'):'')+'</div></div>'+
 '<div data-pane="questions" class="panel"><div class="row between"><h2>会中问答</h2>'+button('语音提问','voiceAsk','','link')+'</div><div class="guide12">可以问本场结论、风险和负责人。</div><textarea id="askText" placeholder="刚才决定了什么？">'+escapeText(askDraft)+'</textarea><div class="row">'+button('提问','askNow','','primary')+button('待办有哪些？','quickQuestion')+'</div><div id="thread">'+threadView()+'</div></div>'+
 '<div class="row" data-pane="private">'+button('摘入收件箱','capture19',mid,'soft')+button('新建关联笔记','newNote',mid,'link')+linked.map(n=>button(n.title,'openNote',n.id,'link')).join('')+'</div>'
}
function threadView(){
 return state.messages.map(t=>'<article><strong>'+escapeText(t.question)+'</strong><p>'+escapeText(t.answer)+'</p><div class="row">'+t.refs.split(',').filter(Boolean).map(i=>button('['+i+']','locate',i,'link')).join('')+'</div></article>').join('')
}
async function askNow(q){
 const room=mid
 if(!q.trim())return notify('请输入问题')
 const holder=$('thread')
 holder.innerHTML='<p class="thinking">正在核对原文…</p>'+threadView()
 try{
  await json('search',{id:room,query:q,ask:true})
  if(mid!==room)return
  if($('askText')?.value===q){askDraft='';$('askText').value=''}
  const result=await json('state?id='+room)
  if(mid===room&&$('thread')){state.messages=result.messages;$('thread').innerHTML=threadView()}
 }catch(e){holder.innerHTML=threadView();throw e}
}
function onPage(){
 if(page==='settings'){
  if(state.settings.minimal)for(const k of ['agent','suggestOnly','autoProgress','autoTasks','agendaCapture','recall','knowledge','archive','semantic','planModel','reviewAudio','diarize']){
   const field=$('config')?.elements.namedItem(k)
   if(field){field.disabled=true;field.title='由极简模式管理'}
  }
  switchConfig(configTab)
  modelView(state.settings,json)
  providerChanged()
  json('models').then(d=>{
   if(!$('inventory'))return
   $('inventory').innerHTML=Object.entries(d.files).map(([name,size])=>'<p>'+escapeText(name)+' · '+(size?size+' MB':'缺少文件')+'</p>').join('')+d.models.map(m=>button(m.name+' · '+m.size+' MB','pickModel',JSON.stringify(m),'link')).join('')+'<small>仅列出磁盘语音文件与正在运行的本机 Ollama 服务。点击语言模型后保存设置。</small>'
  }).catch(e=>notify(e.message))
  json('devices').then(d=>{if($('audioConfig'))$('audioConfig').innerHTML=devicesView(d)}).catch(e=>notify(e.message))
 }
 if(page==='hub'||page==='calendar')updateCalendar().catch(e=>notify(e.message))
}
async function roomAction(action,id){
 const q=$('joinForm')?.elements.url.value.trim()
 if(action==='join'&&!q)return notify('请粘贴会议链接，或选择线下会议')
 const data=action==='joinEvent'?{event:id}:action==='rejoin'?{mid,retry:id==='retry'}:action==='offline'?{url:''}:invitationData($('joinForm'))
 const result=await json('join',data)
 await go('meeting',result.id)
 if(result.reused)return notify('已打开原会议记录，没有重复发起入会')
 if(result.automatic)return notify('已开始核对客户端和会议号')
 if(result.hasLink)notify(result.opened?'已请求打开会议链接，请在客户端确认加入':'无法打开邀请，请检查默认浏览器')
}
async function extra(action,id){
 if(['hub','notes','video','settings'].includes(action)){
  if(action==='notes'&&!editingNote)editingNote=state.notes[0]||{title:'',body:''}
  return go(action)
 }
 if(['join','offline','rejoin','joinEvent'].includes(action))return roomAction(action,id)
 if(action==='recordRoom'){
  const devices=await json('devices')
  popup('会议录音','<form id="capture"><details><summary>录音设备 · '+(state.settings.mic==='default'&&state.settings.system==='default'?'跟随系统默认':'已自定义')+'</summary>'+devicesView(devices)+'</details>'+check('consent','已获得参会人录音许可',false)+'</form><p class="muted">系统回放会收录所选设备的全部声音。</p>'+button('开始录音','beginRoom','','primary'))
 }
 if(action==='beginRoom'){
  await json('room/'+mid+'/record',Object.fromEntries(new FormData($('capture'))))
  dialog.close();await refresh()
 }
 if(action==='append'){
  await json('room/'+mid+'/line',{text:$('manual').value})
  roomDraft='';await refresh()
 }
 if(action==='speechSettings'){await go('settings');return switchConfig('1')}
 if(action==='configTab')return switchConfig(id)
 if(action==='ttsTest'){
  const f=$('config').elements,out=$('ttsResult'),player=$('ttsSample')
  out.textContent='正在合成…'
  player.hidden=true
  if(player.src){player.pause();URL.revokeObjectURL(player.src)}
  try{
   const data=Object.fromEntries(['ttsURL','ttsModel','ttsVoice','ttsToken','ttsAppId'].map(k=>[k,f[k].value]))
   if(data.ttsURL.startsWith('wss://')){
    if(player.dataset.active)return
    const ctx=new AudioContext()
    player.dataset.active='1'
    try{
     await ctx.resume()
     await playStream(await api('tts/test',{...data,stream:true}),ctx,player,out)
    }finally{delete player.dataset.active;await ctx.close()}
    return
   }
   const resp=await api('tts/test',data)
   const blob=await resp.blob()
   if(!player.isConnected)return
   player.src=URL.createObjectURL(blob)
   player.hidden=false
   out.textContent='合成成功，点击播放试听。保存后生效。'
  }catch(e){out.textContent=e.message}
  return
 }
 if(action==='audioTest'){
  const f=$('config').elements,out=$('audioResult'),ticket=++probeTicket,file=$('probeClip').files[0]
  const show=(kind,text)=>{if(ticket===probeTicket&&out.isConnected){out.dataset.kind=kind;out.textContent=text}}
  const issue=probeIssue(f)
  if(issue)return show('warn',issue)
  if(out.dataset.kind==='pending'){--probeTicket;return}
  show('pending',file?'正在识别试音文件…':'正在验证接口，发送 1 秒静音…')
  try{
   const data={audioAppId:f.audioAppId.value,audioURL:f.audioURL.value,audioModel:f.audioModel.value,audioToken:f.audioToken.value,audioConsent:f.audioConsent.checked}
   if(file){
    if(!file.size||file.size>2100000)throw Error('请使用不超过 2 MB 的短 WAV')
    data.clip=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=()=>reject(Error('读取失败'));r.readAsDataURL(file)})
   }
   if(ticket!==probeTicket||!out.isConnected)return
   const result=await json('audio/test',data)
   show(result.decoded?'ok':'info',result.message+' · '+result.elapsed+' ms')
  }catch(e){show('warn',e.message+' · 请核对密钥、模型名和服务地址')}
  return
 }
 if(action==='useProject18'){
  const f=$('config').elements
  if(f.template.value.trim()&&!confirm('替换输入框里的模板？保存设置后才会生效。'))return
  f.format.value='custom'
  f.template.value='## 确认决策\n## 项目进度\n| 内容 | 负责人 | 完成率 | 引用 |\n## 行动项\n| 工作项 | 负责人 | 截止 | 状态 | 调整 | 依据 |\n## 历史参考\n| 会议 | 日期 | 发言人 | 原文 | 引用 |'
  f.template.focus()
  return
 }
 if(action==='preview18'){
  const f=$('config').elements
  const result=await json('template/preview',{format:f.format.value,template:f.template.value,recall:f.recall.checked})
  popup('纪要预览','<p>模拟会议 · 星河上线评审　/　'+result.audit.headings.length+' 个章节 · '+result.audit.history+' 条历史参考</p><article id="officePreview" class="example18"></article><small>仅用于预览。关闭后可继续编辑，点击“保存设置”才会应用。</small>')
  markdown('officePreview',result.body)
  return
 }
 if(action==='probeModels'){
  const form=$('config'),sel=$('availableModels'),status=$('connection')
  const discovery=()=>({...Object.fromEntries([...new FormData(form)].filter(([k])=>['provider','endpoint','protocol','key','planModel'].includes(k))),clearKey:form.elements.clearKey.checked})
  const data=discovery(),before=JSON.stringify(data)
  sel.hidden=true;status.textContent='正在读取服务模型列表，不发送会议内容…'
  try{
   const {models}=await json('settings/discover',data)
   if(!sel.isConnected||JSON.stringify(discovery())!==before){status.textContent='配置已变，请重新探测';return}
   sel.replaceChildren(new Option('选择服务返回的模型…',''),...models.map(x=>new Option(x,x)))
   sel.hidden=!models.length
   status.textContent=models.length?'发现 '+models.length+' 个模型，请选择后测试连接。':'未列出模型，请手填 ID'
  }catch(e){status.textContent=e.message}
  return
 }
 if(action==='testConfig'||action==='saveConfig')return saveConfig(action==='testConfig')
 if(action==='saveNote')return saveNote()
 if(action==='newNote'||action==='openNote'||action==='reportNote'){
  await saveNote()
  editingNote=action==='openNote'?state.notes.find(n=>n.id===Number(id)):action==='reportNote'?{title:current().title+' · 纪要',body:state.reports.find(r=>r.mid===mid).body,meeting:mid}:{title:'',body:'',meeting:id}
  dirty=false
  if(page==='notes'){dialog.close();render()}else await go('notes')
  if(action==='reportNote'){dirty=true;await saveNote()}
  $('noteTitle')?.focus()
 }
 if(action==='removeNote'&&confirm('移入笔记回收站？')){
  await saveNote()
  await json('notes',{...editingNote,delete:true})
  editingNote={title:'',body:''};dirty=false;await refresh()
 }
 if(action==='share12'){
  await saveNote()
  if(!editingNote?.id)throw Error('请先写入笔记内容')
  await json('knowledge',{id:editingNote.id,share:!state.shared.includes(editingNote.id)})
  await refresh();return
 }
 if(action==='noteBot12'){
  const el=$('note'),start=el.selectionStart,end=el.selectionEnd
  noteRange12={el,original:el.value,start,end,source:el.value.slice(start,end)||el.value}
  if(!noteRange12.source.trim())throw Error('请先写入笔记或选中内容')
  popup('笔记助手','<p>'+((start===end)?'范围 · 当前笔记':'范围 · 选中的 '+(end-start)+' 个字符')+'</p><small>最多读取 6000 字。修改需预览确认。</small><textarea id="noteAsk12" placeholder="提问或描述改写要求"></textarea>'+(!['rules','bundled'].includes(state.settings.provider)?check('confirmNote','允许将所选内容发送给当前模型服务',false):'')+button('生成预览','noteRun12','','primary')+'<div id="answer12" class="text"></div>')
  $('noteAsk12').focus();return
 }
 if(action==='noteRun12'){
  const field=$('answer12'),r=noteRange12
  field.textContent='正在核对笔记…'
  const result=await json('note-ai',{source:r.source,question:$('noteAsk12').value,allow:!!dialog.querySelector('[name=confirmNote]:checked')})
  if(!field.isConnected)return
  r.text=result.text
  field.innerHTML='<p>'+escapeText(r.text)+'</p>'+(result.replace&&r.start!==r.end&&r.source.length<=6000?button('替换选区','replace12','','soft'):'')+button('插入到末尾','append12')
  return
 }
 if(action==='replace12'||action==='append12'){
  const r=noteRange12
  if(!r?.el.isConnected||r.original!==r.el.value)throw Error('笔记已更新，请重新选择')
  if(action==='replace12')r.el.setRangeText(r.text,r.start,r.end,'select')
  else r.el.value+='\n\n'+r.text
  r.el.dispatchEvent(new Event('input',{bubbles:true}));dirty=true;dialog.close();r.el.focus();return
 }
 if(action==='polish'){
  const field=$('note'),original=field.value
  const result=await json('transform',{text:original,mode:'polish'})
  if(field.isConnected&&field.value===original&&confirm('替换为以下内容？\n'+result.text)){field.value=result.text;dirty=true}
 }
 if(action==='agentControl'||action==='runAgent'){
  await json('agent/'+mid+'/'+(action==='runAgent'?'run':state.paused?'resume':'pause'),{})
  await refresh()
 }
 if(action==='speak'){
  if(speechSynthesis.speaking)return speechSynthesis.cancel()
  speechSynthesis.speak(new SpeechSynthesisUtterance(state.reports.find(r=>r.mid===mid).body))
 }
 if(action==='locate')jump(id)
 if(action==='voiceAsk')return voiceDialog('voiceAsk')
 if(action==='askNow'||action==='quickQuestion')return askNow(action==='quickQuestion'?'待办有哪些？':$('askText').value)
}
 
function renderReviewError(){
 const el=$('reviewInfo')
 if(!el)return
 const r=state.revision?.[0]
 el.textContent=['未采用','中断','失败'].includes(r?.phase)?r.detail||'会后复核失败':''
 el.hidden=!el.textContent
}
function render(){
 notebookView(null)
 toolbar(page,current(),state);
 document.body.dataset.page=page
 clearAgenda()
 $('legacy').innerHTML=page==='board'?board():['library','hub','video','agentCenter'].includes(page)?'':page==='settings'?settingsPage():page==='notes'?notePage():
 page==='calendar'?calendarPage():page==='voice'?voicePage():page==='search'?heading('跨会检索','根据关键词查找本机会议原文')+searchBox():meeting()
 pageView(page,state,json,async saved=>{state.notes=[saved,...state.notes.filter(n=>n.id!==saved.id)];await act('openNote',String(saved.id))})
 if(page==='meeting'&&current()){updateMeeting();renderReviewError()}
 if(page==='notes'){
  if(editingNote?.id)sessionStorage.noteTabs=JSON.stringify([editingNote.id,...JSON.parse(sessionStorage.noteTabs||'[]').filter(id=>id!==editingNote.id)].slice(0,6))
  notebookView({api,json,read:()=>state,save:saveNote,act,notify,current:()=>editingNote,
   open:async n=>{state.notes=[n,...state.notes.filter(v=>v.id!==n.id)];await act('openNote',String(n.id))},
   refresh:async id=>{await saveNote();await refresh(false);editingNote=state.notes.find(n=>n.id===(id||editingNote?.id))||state.notes[0]||{title:'',body:''};dirty=false;render()}
  })
 }
 onPage()
 afterPage(page,current(),state,markdown)
}
async function refresh(full=true){
 const version=++refreshVersion
 const old=state
 const useCursor=!!old?.cursor&&!full
 const patch=await json('state?id='+mid+(useCursor?'&since='+encodeURIComponent(old.cursor):''))
 if(version!==refreshVersion)return
 const {newLines,...updated}=patch
 if(newLines?.length){
  const last=old.lines.at(-1)
  updated.lines=old.lines.concat(newLines)
  if(last&&newLines[0].start<last.start)updated.lines.sort((a,b)=>a.start-b.start||a.id-b.id)
 }
 state=useCursor?{...old,...updated}:updated
 paintPin()
 recordingView(state)
 if(full||!old){render();return}
 if(page==='meeting'){
  if(old.recordOnly!==state.recordOnly||old.meetings.find(m=>m.id===mid)?.status!==current()?.status||old.reports!==state.reports){render();return}
  answerView()
  if($('signalNotice'))$('signalNotice').innerHTML=state.signals?.length?button('会议联动 · '+state.signals.length,'allSignals','','soft'):''
  renderReviewError()
  if($('joinStatus')){
   $('joinStatus').textContent=callProgress()
   $('joinStatus').dataset.phase=state.connection?.phase||''
  }
  if(old.connection?.phase!==state.connection?.phase||old.joinStatus!==state.joinStatus)meetingHeader(state,current())
  if($('partial'))partialView(state.partial)
  if(old.messages!==state.messages&&$('thread'))$('thread').innerHTML=threadView()
  if((old.signals!==state.signals||JSON.stringify(old.suggestions)!==JSON.stringify(state.suggestions)||old.lines!==state.lines||old.followups!==state.followups||old.items!==state.items)&&$('agentPanel')){
   const temp=document.createElement('div')
   temp.innerHTML=roomPanel()
   $('agentPanel').firstElementChild.replaceWith(temp.firstElementChild)
   afterPage(page,current(),state,markdown)
   showPane(pane)
  }
  if(old.lines!==state.lines||old.items!==state.items)updateMeeting()
  else renderLevels()
  if(!$('levels')?.children.length&&Object.keys(state.levels).length)updateMeeting()
 }else if(['board','library','hub','agentCenter'].includes(page)&&(old.meetings!==state.meetings||old.reports!==state.reports||old.items!==state.items)){
  render()
 }
}
async function go(next,id=''){
 if(next==='settings')configTab='0'
 if(page==='notes'&&dirty)await saveNote()
 if(next==='notes'&&editingNote?.id)editingNote=state.notes.find(x=>x.id===editingNote.id)||editingNote
 if(id!==mid){pane=state.meetings.find(x=>x.id===id)?.status==='已整理'?'report':'transcript';roomDraft='';askDraft=''}
 if(noteDraft!==null&&current()&&noteDraft!==current().note)await json('meeting/'+mid+'/note',{text:noteDraft})
 noteDraft=null
 navigating=true
 if(mid!==id)rangeAnchor=null
 mid=id
 page=next
 match=-1
 dialog.close()
 try{await refresh()}finally{navigating=false}
 window.scrollTo(0,0)
}
async function createDialog(){
 const devices=await json('devices')
 const options=loop=>option('default','跟随系统默认',state.settings[loop?'system':'mic'])+option('','关闭',state.settings[loop?'system':'mic'])+devices.filter(d=>d.loop===loop).map(d=>option(d.id,d.name,state.settings[loop?'system':'mic'])).join('')
 popup('导入会议','<form id="create"><label>会议名称<input name="title" placeholder="默认以时间命名"></label><label>记录方式<select name="mode" id="mode"><option value="live">实时录音</option><option value="file">导入音频</option><option value="participants">多人分轨 · 每人一份录音</option><option value="text">粘贴文字</option></select></label>'+
 '<div id="live"><details><summary>录音设备 · 默认跟随系统</summary><label>麦克风<select name="mic">'+options(false)+'</select></label><label>系统声音<select name="system">'+options(true)+'</select></label></details><small>'+
 (devices.some(d=>!d.loop)?'可分别选择两路输入。':'当前没有可用麦克风，可选系统回放或导入文件。')+' 系统声包含该设备的全部回放。录制时请保持服务运行。</small><label><input type="checkbox" id="consent"> 已获录音许可</label></div>'+
 '<div id="participants" hidden><p>选择 2–8 份同一时刻开始、时长相差不超过 1 秒的独立录音。每人一轨，本机转写。请勿选择重复的会议混音。</p><input id="personFiles" type="file" multiple accept=".wav,.flac,.ogg,.mp3"><div id="trackNames"></div></div>'+
 '<div id="file" hidden><input name="file" type="file" accept=".wav,.mp3,.ogg,.flac"><small>支持 WAV、MP3、FLAC、OGG，最长 4 小时。</small></div>'+
 '<div id="text" hidden><textarea name="text" rows="7" placeholder="每行一位发言人，可写成 周宁：我明天负责提交报告。"></textarea></div></form>'+button('开始处理','create','','primary'))
 $('personFiles').onchange=e=>{
  const files=Array.from(e.target.files)
  $('trackNames').innerHTML=files.length<2||files.length>8?'<p>请选择 2 至 8 份录音</p>':files.map((f,i)=>'<label>'+escapeText(f.name)+'<input name="names" maxlength="36" placeholder="发言人 '+(i+1)+'"></label>').join('')
 }
 $('mode').value='file';$('mode').dispatchEvent(new Event('change',{bubbles:true}))
}
async function create(){
 const form=new FormData($('create'))
 if(form.get('mode')==='live'&&!$('consent').checked)throw new Error('请确认已取得录音许可')
 if(form.get('mode')==='live')form.set('consent','yes')
 if(form.get('mode')!=='file')form.delete('file')
 else if(!form.get('file').size)throw new Error('请先选择音频文件')
 if(form.get('mode')==='participants'){
  const tracks=Array.from($('personFiles').files)
  if(tracks.length<2||tracks.length>8)throw Error('请选择 2 至 8 份独立录音')
  if(tracks.reduce((n,f)=>n+f.size,0)>1023*1024**2)throw Error('录音合计须小于 1 GB')
  tracks.forEach(file=>form.append('tracks',file))
 }
 const result=await json(form.get('mode')==='participants'?'participant-recordings':'meeting',form)
 await go('meeting',result.id)
}
function searchBox(){
 return '<div class="row"><label class="grow"><input id="query" placeholder="例如 谁负责提交报告？"></label>'+button('查找原文','lookup','','primary')+'</div><div id="hits"></div>'
}
function edit(item){
 popup('核对'+item.kind,'<form id="item"><textarea name="text">'+escapeText(item.text)+'</textarea><label>负责人<input name="owner" value="'+escapeText(item.owner)+'"></label><label>期限<input name="due" value="'+escapeText(item.due)+'"></label></form><div class="row">'+button('确认保存','save',item.id,'primary')+button('忽略','ignore',item.id)+'</div>')
}
async function exportMeeting(format='report'){
 const m=current(),room=mid
 const fmt=format==='report'?'md':format
 const report=state.reports.find(r=>r.mid===room)?.body
 const data=await json('meeting/'+room+'/transcript',{format:fmt})
 const sections=['# '+m.title,m.created,report||'']
 if(format==='report'){
  for(const kind of kinds){
   const confirmed=state.items.filter(i=>i.m===room&&i.kind===kind&&['已确认','已完成'].includes(i.state))
   if(confirmed.length)sections.push('## 已审核 · '+kind,...confirmed.map(i=>'- '+[i.text,i.owner,i.due,i.state,i.track==='text'?'原文 #'+i.line:clock(i.start)].filter(Boolean).join(' · ')))
  }
  sections.push('## 逐字稿')
 }
 const text=format==='report'?[...sections,data.text].join('\n\n'):data.text
 const link=document.createElement('a')
 link.download=(m.title.replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').slice(0,100)||'会议')+(format==='report'?' · 纪要':' · 逐字稿')+'.'+fmt
 link.href=URL.createObjectURL(new Blob(['\uFEFF',text],{type:'text/plain;charset=utf-8'}))
 document.body.appendChild(link)
 link.click()
 link.remove()
 if(dialog.open)dialog.close()
 setTimeout(()=>URL.revokeObjectURL(link.href),60000)
}
async function speakerGroups(){
 const room=mid
 const {groups}=await json('speaker-groups/'+room)
 if(mid!==room||!dialog.open)return
 if(!groups.length)return notify('未找到清晰的分组发言。请开启多人分离并执行全轨复核，或单独录制声纹。')
 popup('按说话人提取声纹','<p>使用最近一次复核分组或当前逐字稿。先试听，勾选同一人清晰独讲的片段。每组最多列出 8 段，单段最多取前 12 秒。</p><label>发言人<select id="groupId">'+groups.map(g=>option(g.id,({mic:'麦克风',system:'系统声',file:'录音文件'}[g.track])+' · '+g.label+' · '+g.clips.length+' 段',groups[0].id)).join('')+'</select></label><div id="groupClips"></div><audio id="preview" controls hidden></audio><label>保存为<input id="groupName" maxlength="50" placeholder="填写真实姓名"></label><label><input id="groupConsent" type="checkbox">已获本人授权在本机保存声纹</label>'+button('提取并加入声纹库','groupSave','','primary'))
 const picker=$('groupId'),player=$('preview')
 picker.onchange=()=>{
  player.pause();player.hidden=true
  if(player.src)URL.revokeObjectURL(player.src)
  $('groupConsent').checked=false;$('groupName').value='';$('message').textContent=''
  const g=groups.find(x=>x.id===picker.value)
  $('groupClips').innerHTML=g.clips.map((x,i)=>'<div class="row"><label class="fill11"><input type="checkbox" value="'+i+'">'+clock(x.start)+' · '+escapeText(x.text)+'</label>'+button('试听','groupPlay',i,'link')+'</div>').join('')
 }
 picker.onchange()
}
async function groupAction(action,id){
 const group=$('groupId').value,player=$('preview'),url='speaker-groups/'+mid
 if(action==='groupPlay'){
  const clip=await (await api(url,{op:'preview',group,indices:[Number(id)]})).blob()
  if(!player.isConnected||!dialog.open||$('groupId').value!==group)return
  if(player.src)URL.revokeObjectURL(player.src)
  player.src=URL.createObjectURL(clip);player.hidden=false;return player.play()
 }
 const indices=Array.from($('groupClips').querySelectorAll('input:checked'),x=>Number(x.value))
 if(!indices.length)return notify('请先勾选同一人的清晰发言')
 const result=await json(url,{op:'save',group,indices,name:$('groupName').value.trim(),consent:$('groupConsent').checked})
 player.pause();if(player.src)URL.revokeObjectURL(player.src)
 await refresh()
 if(!player.isConnected||!dialog.open)return
 popup('声纹已加入本机库','<p>'+escapeText(result.name)+' · 从 '+result.count+' 段中保存 1 份代表声纹，跳过 '+result.skipped+' 段。请重新复核后再采用新的姓名。</p>'+button('继续登记其他人','groupVoice','','primary')+button('完成','close'))
}
function voiceDialog(mode,line=''){
 voiceFile=null
 popup(['dictate','voiceAsk'].includes(mode)?'语音输入':mode==='compare'?'声纹比对':'注册声纹',
 '<form id="voiceForm"><input type="hidden" name="mode" value="'+mode+'"><input type="hidden" name="line" value="'+line+'">'+
 (mode==='enroll'?'<label>姓名<input name="name" autocomplete="off"></label>':'')+
 (line?'<p>请确认这段录音只有一位发言人。</p><blockquote>'+escapeText(state.lines.find(l=>String(l.id)===String(line))?.text?.slice(0,150)||'')+'</blockquote>':'<label>选择单人录音<input type="file" name="file" accept=".wav,.flac,.ogg,.mp3"></label>')+'</form>'+
 (line?'':(['enroll','compare'].includes(mode)?'<p>请自然朗读　大家好，我们先核对本周交付进度。第二批二十四台设备，周三下午三点送达。如果计划有变化，请提前告诉我。</p>':'')+'<div class="row">'+button('开始录制','record')+'<meter id="micLevel" aria-label="麦克风电平" min="0" max="1" value="0"></meter><small id="recordState">最长 90 秒</small></div><audio controls id="preview" hidden></audio>')+
 (['dictate','voiceAsk'].includes(mode)?'':'<label><input id="permission" type="checkbox"> 已获本人授权用于声纹处理</label>')+
 button(['dictate','voiceAsk'].includes(mode)?'转成文字':mode==='compare'?'提取并比对':'提取并保存声纹','submitVoice','','primary'))
}
function stopRecord(save){
 if(!recorder)return
 const {stream,ctx,processor,parts,timeout}=recorder
 clearTimeout(timeout)
 processor.disconnect()
 stream.getTracks().forEach(t=>t.stop())
 ctx.close()
 recorder=null
 if(!save)return
 const length=parts.reduce((n,x)=>n+x.length,0)
 const view=new DataView(new ArrayBuffer(44+2*length))
 const stamp=(offset,text)=>[...text].forEach((x,i)=>view.setUint8(offset+i,x.charCodeAt(0)))
 stamp(0,'RIFF')
 view.setUint32(4,36+2*length,true)
 stamp(8,'WAVEfmt ')
 view.setUint32(16,16,true)
 view.setUint16(20,1,true)
 view.setUint16(22,1,true)
 view.setUint32(24,ctx.sampleRate,true)
 view.setUint32(28,2*ctx.sampleRate,true)
 view.setUint16(32,2,true)
 view.setUint16(34,16,true)
 stamp(36,'data')
 view.setUint32(40,length*2,true)
 let pos=44
 for(const part of parts)for(const x of part){view.setInt16(pos,Math.max(-1,Math.min(1,x))*32767,true);pos+=2}
 voiceFile=new File([view.buffer],'voice.wav',{type:'audio/wav'})
 const preview=$('preview')
 URL.revokeObjectURL(preview.src)
 preview.src=URL.createObjectURL(voiceFile)
 preview.hidden=false
 $('recordState').textContent='已录制 '+(length/ctx.sampleRate).toFixed(1)+' 秒'
 dialog.querySelector('[data-action=record]').textContent='重新录制'
}
async function record(b){
 if(recorder)return stopRecord(true)
 if(state.meetings.some(m=>m.status==='录制中'))throw new Error('请先暂停会议录音并确认会议端静音')
 const stream=await navigator.mediaDevices.getUserMedia({audio:true})
 if(!b.isConnected||!dialog.open){stream.getTracks().forEach(t=>t.stop());return}
 const ctx=new AudioContext()
 const processor=ctx.createScriptProcessor(4096,1,1)
 const parts=[]
 processor.onaudioprocess=e=>{
  const samples=e.inputBuffer.getChannelData(0).slice()
  parts.push(samples)
  if($('micLevel'))$('micLevel').value=Math.min(1,Math.sqrt(samples.reduce((s,x)=>s+x*x,0)/samples.length)*6)
 }
 ctx.createMediaStreamSource(stream).connect(processor)
 processor.connect(ctx.destination)
 recorder={ctx,stream,processor,parts,timeout:setTimeout(()=>stopRecord(true),$('ownConsent')?14800:90000)}
 b.textContent='停止录制'
 $('recordState').textContent='录制中'
}
async function submitVoice(){
 if(recorder)stopRecord(true)
 const form=new FormData($('voiceForm'))
 if($('permission')&&!$('permission').checked)throw new Error('需确认已取得授权')
 if(voiceFile)form.set('file',voiceFile)
 if(!form.get('line')&&!form.get('file')?.size)throw new Error('请先录制或选择文件')
 const asking=form.get('mode')==='voiceAsk'
 if(asking)form.set('mode','dictate')
 const result=await json('voice',form)
 if(asking){dialog.close();askDraft=result.text;$('askText').value=askDraft;$('askText').focus();return}
 if(form.get('mode')==='compare'){
  notify((result.name||'未匹配到已注册人员')+' · '+result.dim+' 维 · 相似度 '+(result.score??'无可比较样本'))
  return
 }
 dialog.close()
 if(form.get('mode')==='dictate'){
  if(page==='voice'){
   popup('听写预览','<label>核对文字<textarea id="spokenText" rows="7">'+escapeText(result.text)+'</textarea></label>'+button('保存到私人笔记','saveSpoken','','primary'))
   return
  }
  $('note').value=[$('note').value,result.text].filter(Boolean).join('\n')
  if(page==='notes')dirty=true
  else noteDraft=$('note').value
  notify(result.text?'已填入笔记，请检查后保存':'未检测到文字')
 }else{
  await refresh()
  if(page==='meeting'&&current()?.status==='已整理'&&state.lines.some(l=>l.track!=='text')){
   popup('声纹已保存','<p>'+escapeText(result.name)+' · 已加入本机声纹库，可立即重新识别本场发言。</p>'+button('重识别本场','rematch','','primary')+button('完成','close'))
  }else notify('已保存声纹 · '+result.name+' · '+result.dim+' 维')
 }
}
function jump(line){
 showPane('transcript')
 if(!$('line'+line)){
  const i=state.lines.findIndex(l=>String(l.id)===String(line))
  if(i<0)return notify('这条发言已经更新')
  rangeAnchor=state.lines[Math.max(0,i-30)].id
  drawTranscript()
 }
 const el=$('line'+line)
 if(!el)return
 document.querySelectorAll('.line.focus').forEach(node=>node.classList.remove('focus'))
 el.classList.add('focus')
 el.scrollIntoView({block:'center'})
}
let harnessSeq=0
async function harnessView(op='view',id,extra={}){
 const seq=++harnessSeq,room=mid
 const typed=$('agentGoal')?.value||''
 const data=await json('harness/'+room,{op,id,...extra})
 if(seq!==harnessSeq||room!==mid)return
 const r=data.current,esc=escapeText,btn=button
 const pending=r&&['排队','执行中'].includes(r.phase)
 const kind={live:'会中',post:'会后',manual:'指定目标'}
 const pinned=new Set(data.pinned.map(x=>Number(x.id)))
 const ref=x=>'<div class="agentRef"><span>'+esc(x.text)+'</span>'+
   (x.note?btn('打开笔记','agentDoc',x.note,'link'):btn('原话 ↗','agentSource',x.mid+':'+x.line,'link')+
    (x.mid===mid&&state.settings.recall&&!pinned.has(Number(x.line))?btn('记住','agentPin',x.line,'link'):''))+'</div>'
 const panel='<div class="agentFlow">'+btn('审核记录与长期记忆','audit30','','soft')+'<p class="muted">'+(data.model?'深度任务由所选模型规划，会中实时检查在本机执行。':'本机规划 · 在设置的自动化中可启用模型规划。')+'</p>'+
  '<label>本次目标<input id="agentGoal" maxlength="240" placeholder="例如：回顾上次决定，核对交接和逾期风险"></label>'+
  '<div class="row">'+btn('执行目标','agentStart','','primary')+btn('查历史与资料','agentQuick','查上次会议、历史记忆和相关文档')+btn('上次未结','agentQuick','查询上次任务和遗留的未完成事项')+btn('检查任务','agentQuick','检查任务进度与交接、风险、负责人和期限')+'</div>'+
  (r?'<div class="row between"><h3>'+esc(kind[r.lane]+' · '+r.goal)+'</h3><span class="tag">'+esc(r.phase)+'</span></div>'+
  (pending?btn('取消执行','agentCancel',r.id,'link'):'')+
  r.steps.map((s,i)=>'<section class="agentStep"><strong>'+esc((i+1)+' · '+s.label)+'</strong> <small>'+esc(s.runtime)+' · '+esc(s.mode)+' · '+s.ms+' ms</small>'+
  (s.refs.map(ref).join('')||'<p class="muted">暂无可核对的来源</p>')+'</section>').join('')+
  (r.choices||[]).map((x,i)=>'<div class="agentRef"><span>'+esc(x.text)+'</span>'+btn(x.tool==='approve_task'?'确认待办':'加入日历','agentApprove',i,'soft')+'</div>').join('')+
  (r.stale?'<p>依据或授权已变化，相关内容已隐藏。</p>':'')+
  (r.note?btn('打开跟进笔记','agentDoc',r.note):!pending&&!r.stale&&!r.saved&&r.steps.some(s=>s.refs.length)?btn('确认存为私人笔记','agentSave',r.id,'primary'):'')+
  (!pending?btn('重新规划','agentQuick',r.goal,'link'):''):'<p>输入目标，或等待本场新增转写。</p>')+
  '<details><summary>本场长期记忆 · '+data.pinned.length+'</summary><p>记住原话后可在后续会议中召回。修改或删除原话后自动失效。取消记忆不影响已确认任务。</p>'+
  data.pinned.map(x=>'<p>'+esc(x.text.slice(0,160))+btn('取消记忆','agentForget',x.id,'link')+'</p>').join('')+'</details>'+
  '<details><summary>最近执行 · '+data.runs.length+'</summary>'+data.runs.map(x=>btn(kind[x.lane]+' · '+x.goal+' · '+x.phase,'agentRunView',x.id,'link')).join('')+'</details></div>'
 if(op==='poll'&&(!dialog.open||!$('agentGoal')))return
 const draft=$('agentGoal')?.value??typed
 popup('自主任务',panel)
 $('agentGoal').value=draft
 dialog.dataset.proof=r?.proof||''
 dialog.approval={mid:room,id:r?.id,choices:r?.choices,proof:r?.proof}
 if(pending){
  const token=$('agentGoal')
  setTimeout(()=>{if(dialog.open&&token===$('agentGoal')&&seq===harnessSeq&&room===mid){
   if(document.activeElement===token&&token.value)return
   harnessView('poll',r.id).catch(e=>notify(e.message))
  }},800)
 }
}

async function act(action,id,b){
 if(action==='agentCenter')return go('agentCenter')
 if(action==='agentRoom'||action==='agentMinutes'){
  await go('meeting',id)
  showPane('report')
  if(action==='agentRoom')return harnessView()
  return
 }
 if(action==='minimal30'&&!state.settings.minimal){
  return popup('极简模式','<p>首页只留日程、任务进度和清单。Agent 自动整理、归档并跟进日程。</p><p>自动记录将使用麦克风与系统回放，已有触发规则保持不变。</p><div class="row">'+button('已获录音许可，开启自动记录','minimalOn','record','primary')+button('沿用现有录音设置','minimalOn','keep','soft')+'</div>')
 }
 if(action==='minimalOn'||action==='minimal30'){
  if(page==='notes'&&dirty)await saveNote()
  await json('minimal',{active:action==='minimalOn',record:id==='record'})
  dialog.close()
  await refresh()
  return
 }

 if(action==='noteTool22')return Array.from(document.querySelectorAll('.nbTop button')).find(el=>el.textContent.trim()===id)?.click()
 if(action==='audit30')return auditPanel30()
 if(action==='auditSettings'){dialog.close();await go('settings');return switchConfig('2')}
 if(action==='clip30')return clipPanel30()
 if(action==='openVideo23'){sessionStorage.echoReading=id;delete sessionStorage.echoAt;return go('video')}
 if(action==='quickSave23'){
  const body=$('quickText23').value.trim()
  if(!body)throw Error('请先写下内容')
  await json('workspace',{action:'capture',kind:'文字',body,tag:'速记'})
  dialog.close();notify('已存入笔记收件箱');return
 }
 if(action==='capture19'){
  if(page!=='meeting'){
   popup('速记','<textarea id="quickText23" rows="7" placeholder="随手写下想法或待办…"></textarea>'+button('存入收件箱','quickSave23','','primary'))
   $('quickText23').focus();return
  }
  if(page==='meeting'){
   const line=state.lines.at(-1),privateText=$('note')?.value.trim()
   const body=privateText||line?.text
   if(!body)throw Error('请先写下笔记或等候发言')
   await json('workspace',{action:'capture',kind:'会议',body:body+'\n\n回声会议 · '+mid,tag:current().title})
   notify('已摘入笔记收件箱，会议继续记录')
  }
  return
 }
 if(action==='noteTag'){$('noteFilter').value=id;$('noteList').innerHTML=noteList(id);return}
 if(action==='noteMap18')return outline18($('noteTitle').value,$('note').value)
 if(action==='chapters30'||action==='enrich30')return chapterPanel30(action==='enrich30')
 if(action==='expandMap30'){dialog.classList.toggle('bigMap30');return}
 if(action==='meetingMap18')return outline18(current().title,state.reports.find(r=>r.mid===mid)?.body||'')
 if(action==='cue18'||action==='sourceVideo'){
  const [video,at]=String(id).split('|');id=video;delete sessionStorage.echoAt
  if(at)sessionStorage.echoAt=at
  if(id!=='demo'&&!(await json('video',{action:'list'})).some(x=>x.id===id))return notify('视频已移除，摘录仍保存在笔记中')
  sessionStorage.echoReading=id;return go('video')
 }
 if(action==='versions'){
  await saveNote()
  const rows=editingNote?.id?await json('notes/'+editingNote.id+'/history'):[]
  popup('版本历史',rows.map(n=>'<details><summary>'+escapeText(n.updated+' · '+n.title)+'</summary><pre style="white-space:pre-wrap">'+escapeText(n.body)+'</pre>'+button('恢复为新副本','copyVersion',n.version)+'</details>').join('')||'暂无历史版本。修改后保留最近十版。')
  dialog.historyRows=rows;return
 }
 if(action==='copyVersion'){
  const n=dialog.historyRows.find(x=>x.version===Number(id))
  const saved=await json('notes',{title:n.title+' · 恢复',body:n.body})
  state.notes.unshift(saved);dialog.close();return act('openNote',String(saved.id))
 }
 if(action==='agentFlow'||action==='agentRunView')return harnessView('view',id||undefined)
 if(action==='agentStart'||action==='agentQuick')return harnessView('start',undefined,{goal:id||$('agentGoal').value})
 if(action==='agentApprove'){
  const a=dialog.approval,x=a?.choices?.[Number(id)]
  if(!x||a.mid!==mid||!confirm(b.textContent+'？\n'+x.text))return
  b.disabled=true
  try{await json('harness/'+mid,{op:'approve',confirmed:true,id:a.id,choice:x,proof:a.proof})
   dialog.close();await refresh();notify('已通过 DSH · MCP 写入，工作台已更新')
  }finally{b.disabled=false}
  return
 }
 if(action==='voicePrefs'){await go('settings');return act('configTab','2')}
 if(action==='tryVoice'){voiceDialog('dictate');return}
 if(action==='saveSpoken'){
  const body=$('spokenText').value.trim()
  if(!body)throw new Error('请先填写内容')
  const note=await json('notes',{title:'语音笔记 · '+body.slice(0,18),body})
  dialog.close();await refresh();return act('openNote',String(note.id))
 }
 if(action==='libraryDelete'){
  const m=state.meetings.find(m=>m.id===id)
  if(!m||!confirm('永久删除「'+m.title+'」的录音、转写和关联工作台条目？此操作无法撤销。'))return
  await json('meeting/'+id+'/delete',{});await refresh();notify('已删除会议');return
 }
 if(action==='agentCancel')return harnessView('cancel',id)
 if(action==='agentPin'||action==='agentForget')return harnessView(action==='agentPin'?'pin':'forget',undefined,{line:Number(id)})
 if(action==='agentSource'){dialog.close();return act('hit',id)}
 if(action==='agentSave'||action==='agentDoc'){
  const key=action==='agentSave'?(await json('harness/'+mid,{op:'save',id,proof:dialog.dataset.proof})).note:id
  dialog.close();await refresh();return act('openNote',String(key))
 }
 if(await extras(action,id,b))return
 if(action==='range13'){
  const last=id==='last'
  const start=last?Math.max(0,state.lines.length-rangeLength):Number(id)
  rangeAnchor=last&&busy(current())?null:state.lines[start]?.id??null
  drawTranscript()
  const anchor=last?$('lines').lastElementChild:document.querySelector('.range13')
  anchor?.scrollIntoView({block:last?'end':'start'})
  return
 }
 if(action==='pin')return pinMinutes()
 if(action==='pickModel'){
  switchConfig('0')
  const m=JSON.parse(id)
  $('provider').value=m.endpoint==='http://127.0.0.1:18764'&&m.name==='qwen2.5:1.5b'?'bundled':'ollama';providerChanged()
  $('config').elements.endpoint.value=m.endpoint
  $('config').elements.model.value=m.name
  return
 }
 if(action==='privateNote'){await go('meeting',id);return showPane('private')}
 if(action==='expandAnswer'){openAnswer=id===openAnswer?'':id;answerView();return}
 if(action==='dismissAnswer'){dismissedAnswer=id;answerView();return}
 if(action==='pane')return showPane(id)
 if(action==='detected'){const r=await json('join',{title:id,url:''});return go('meeting',r.id)}
 if(action==='readInvite'){
  const form=b.closest('form')
  let text
  try{text=await navigator.clipboard.readText()}catch{throw Error('无法读取剪贴板，请在邀请框按 Ctrl + V')}
  if(!form.isConnected)return
  if(!text||text.length>4096)throw Error('请选择一段会议邀请')
  const probe=document.createElement('form')
  probe.innerHTML='<textarea name="url"></textarea><input name="automatic" value="on">'
  probe.elements.url.value=text
  if(!/https:\/\//i.test(text)&&form.elements.platform.value&&form.elements.platform.value!=='local'){
   const el=document.createElement('input')
   el.name='platform';el.value=form.elements.platform.value;probe.append(el)
  }
  const data=invitationData(probe)
  const link=text.match(/https:\/\/[^\s，。；、<>【】「」“”]+/i)
  if(link){
   const u=new URL(link[0])
   if(u.username||u.password||!/(^|\.)(meeting\.tencent\.com|meeting\.qq\.com|vc\.feishu\.cn|meeting\.dingtalk\.com|meet\.google\.com|teams\.microsoft\.com|teams\.live\.com|teams\.cloud\.microsoft|zoom\.us|zoom\.com|webex\.com)$/.test(u.hostname))throw Error('请核对会议链接域名')
  }
  const needsCode=!link
  if(needsCode&&!data.platform)throw Error('请选择会议平台')
  form.elements.url.value=needsCode?data.url:link[0].replace(/[).,;\]】]+$/,'')+(data.platform&&validateMeetingCode(data.url).ok?' 会议号: '+data.url:'')
  form.elements.platform.value=data.platform||''
  form.querySelector('.inviteStatus').textContent=(platforms.find(x=>x.id===data.platform)?.name||'已识别链接')+' · '+(needsCode?'请核对号码并勾选自动加入':'请确认后继续')
  return
 }
 if(action==='joinDialog')return popup('加入会议','<form id="joinForm">'+inviteFields()+'<label>会议主题<input name="title" id="roomTitle" placeholder="可选"></label>'+check('automatic','尝试自动加入桌面客户端',false)+'</form>'+button('加入会议','join','','primary'))
 const item=state.items.find(i=>String(i.id)===id)
 const line=state.lines.find(l=>String(l.id)===id)
 if(action==='dockStop'||action==='dockToggle'){
  const operation=action==='dockStop'?'stop':state.meetings.find(x=>x.id===id).status==='已暂停'?'resume':'pause'
  await json('meeting/'+id+'/'+operation,{})
  return go('meeting',id)
 }
 if(action==='schedule'){
  await updateCalendar(invitationData($('schedule')))
  $('schedule')?.reset()
  return
 }
 if(action==='cancel')return updateCalendar({cancel:id})
 if(action==='calendar'&&id)agendaTarget=id
 if(['board','library','search','voice','calendar'].includes(action))return go(action)
 if(action==='meeting')return go(action,id)
 if(action==='close')return dialog.close()
 if(action==='new')return createDialog()
 if(action==='create')return create()
 if(action==='expandItems'){expandedItems=expandedItems===id?'':id;if(page==='meeting')updateMeeting();else render();return}
 if(action==='filter'){expandedItems='';filter=id;render();return}
 if(action==='rematch'){
  if(!confirm('按当前声纹库重新匹配本场全部发言？已核对的待办保持原负责人。'))return
  if(dialog.open)dialog.close()
  b.textContent='匹配中…'
  const result=await json('rematch/'+mid,{run:true})
  await refresh()
  return notify('已匹配 '+result.count+' / '+result.total+' 段')
 }
 if(action==='exportText')return popup('导出完整逐字稿','<p>保留发言人和录音时间。纯文字发言保留原文编号。</p><div class="row">'+button('文本 TXT','transcriptFile','txt','primary')+button('Markdown','transcriptFile','md')+button('字幕 SRT','transcriptFile','srt')+'</div>')
 if(action==='transcriptFile')return exportMeeting(id)
 if(action==='export')return exportMeeting()
 if(action==='checkContext'){
  showPane('questions')
  return askNow('请核对这项任务的负责人和期限，明确列出仍需追问的信息，引用原文。任务：'+item.text)
 }
 if(action==='edit')return edit(item)
 if(action==='ask')return popup(state.model?'本场提问 · '+escapeText(state.model):'本场提问 · 原文检索',searchBox())
 if(action==='recent')return popup('最近三句',state.lines.slice(-3).map(l=>'<p>'+escapeText(l.text)+'</p>').join('')||'暂无转录')
 if(action==='lookup'){
  const q=$('query').value.trim()
  const {hits,answer,library=[]}=await json('search',{id:mid,query:q,ask:Boolean(state.model)})
  if($('hits'))$('hits').innerHTML=library.map(d=>'<p>'+button('知识 · '+d.title,'openNote',d.id,'soft')+' '+escapeText(d.excerpt)+'</p>').join('')+(answer?'<article class="text">'+escapeText(answer)+'</article>':'')+hits.map(l=>'<article><small>['+l.id+'] '+escapeText(l.title)+'</small><p>'+escapeText(l.text)+'</p>'+button('定位原文','hit',l.m+':'+l.id,'link')+'</article>').join('')||empty('未找到相关原文')
  return
 }
 if(action==='find'){
  const hits=transcriptMatches(state.lines.map(l=>({...l,startMs:l.id})),$('find').value)
  if(!hits.length)return notify('没有匹配')
  match=stepTranscriptMatch(match,1,hits.length)
  jump(hits[match].key.split(':')[1])
  return
 }
 if(action==='source'||action==='hit'){
  const [meeting,key]=item?[item.m,item.line]:id.split(':')
  await go('meeting',meeting)
  jump(key)
  return
 }
 if(['save','confirm','done','ignore'].includes(action)){
  const values=action==='save'?Object.fromEntries(new FormData($('item'))):item
  const next=action==='ignore'?'已忽略':action==='done'&&item.state!=='已完成'?'已完成':'已确认'
  await json('item/'+id,{...values,state:next,previous:[item.text,item.owner,item.due,item.state]})
  dialog.close()
  await refresh()
  return
 }
 if(['pause','stop','resume','delete','note','resumeFile'].includes(action)){
  if(action==='delete'&&!confirm('删除这场会议的原文、录音和工作台条目？'))return
  await json('meeting/'+mid+'/'+action,{text:$('note')?.value})
  if(action==='stop')pane='report'
  if(action==='delete'){noteDraft=null;return go('library')}
  if(action==='note'){noteDraft=null;notify('笔记已保存')}
  await refresh()
  return
 }
 if(action==='play'){
  if(busy(current()))return notify('音轨封存后可回放')
  const audio=$('audio')
  if(playbackUrl)URL.revokeObjectURL(playbackUrl)
  playbackUrl=URL.createObjectURL(await (await api('audio/'+mid+'/'+line.track)).blob())
  audio.src=playbackUrl
  audio.currentTime=line.start/16000
  $('player').hidden=false
  return audio.play()
 }
 if(action==='hidePlayer'){$('audio').pause();$('player').hidden=true;return}
 if(action==='voiceHub')return popup('声纹识别与保存',voiceActions(page==='meeting')+'<p>录制或上传 8–20 秒单人讲话，填写姓名后保存。样本留在本机，供后续会议匹配。</p>')
 if(action==='voiceLibrary'){dialog.close();return go('voice')}
 if(action==='voiceModels'){dialog.close();if(page!=='settings')await go('settings');switchConfig('3');$('packs12')?.scrollIntoView({block:'center'});return}
 if(action==='voiceLines'){dialog.close();showPane('transcript');return notify('找到单人发言，先回放，再点击「提取并保存声纹」。')}
 if(['extract','enroll','compare','groupVoice'].includes(action)&&!state.speakerReady)return popup('安装声纹组件','<p>识别和保存需要本地声纹模型。进入本地模型库安装「声纹与分离」后再试。</p>'+button('打开本地模型库','voiceModels','','primary'))
 if(action==='groupVoice')return speakerGroups()
 if(action==='groupPlay'||action==='groupSave')return groupAction(action,id)
 if(action==='extract')return voiceDialog('enroll',id)
 if(['enroll','compare','dictate'].includes(action))return voiceDialog(action)
 if(action==='record')return record(b)
 if(action==='submitVoice')return submitVoice()
 if(action==='removeVoice'&&confirm('删除这条声纹样本？')){
  const form=new FormData()
  form.set('mode','delete')
  form.set('id',id)
  await json('voice',form)
  await refresh()
  return
 }
 return extra(action,id)
}
dialog.addEventListener('close',()=>{
 stopRecord(false)
 if($('preview')){$('preview').pause();URL.revokeObjectURL($('preview').src)}
 voiceFile=null
})
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-action]')
 if(!b)return
 b.disabled=true
 try{await act(b.dataset.action,b.dataset.id,b)}
 catch(error){notify(error.message)}
 finally{b.disabled=false;if(b.dataset.action==='rematch')b.textContent='重识别声纹'}
})
document.addEventListener('change',e=>{
 if(e.target.id==='availableModels'&&e.target.value)$('config').elements.model.value=e.target.value
 if(e.target.id==='provider')providerChanged()
 if(e.target.name==='endpoint'||e.target.name==='key')$('availableModels').hidden=true
 if(e.target.id==='ttsService'){
  const v=e.target.value,f=$('config').elements
  f.cloudTTS.checked=v!=='local';$('ttsRemote').hidden=!f.cloudTTS.checked
  f.ttsAppId.value=''
  f.ttsURL.value=v.startsWith('volc')?'wss://openspeech.bytedance.com/api/v3/'+(v==='volcplan'?'plan/':'')+'tts/bidirection':v==='aliyun'?'wss://dashscope.aliyuncs.com/api-ws/v1/inference':v==='openai'?'https://api.openai.com/v1/audio/speech':''
  f.ttsModel.value=v.startsWith('volc')?'seed-tts-2.0':v==='aliyun'?'cosyvoice-v3-flash':v==='openai'?'gpt-4o-mini-tts':''
  f.ttsVoice.value=v.startsWith('volc')?'zh_female_gaolengyujie_uranus_bigtts':v==='aliyun'?'longanyang':v==='openai'?'alloy':''
  f.ttsToken.value='';$('ttsResult').textContent=''
  delete $('ttsSample').dataset.active;$('ttsSample').pause();$('ttsSample').hidden=true
 }
 if(e.target.id==='audioService'){
  const v=e.target.value,f=$('config').elements
  f.cloudAudio.checked=v!=='local';$('audioRemote').hidden=!f.cloudAudio.checked
  f.audioAppId.value=''
  f.audioURL.value=v.startsWith('volc')?'wss://openspeech.bytedance.com/api/v3/'+(v==='volcplan'?'plan/':'')+'sauc/bigmodel_async':v==='aliyun'?'wss://dashscope.aliyuncs.com/api-ws/v1/inference':v==='openai'?'https://api.openai.com/v1/audio/transcriptions':''
  f.audioModel.value=v.startsWith('volc')?'volc.seedasr.sauc.duration':v==='aliyun'?'paraformer-realtime-v2':v==='openai'?'whisper-1':''
  f.audioToken.value='';f.audioConsent.checked=f.cloudDictation.checked=f.cloudReview.checked=false
  $('audioResult').textContent=''
 }
 if(e.target.matches('#editor [name]')){
  dirty=true;clearTimeout(autoNoteTimer)
  autoNoteTimer=setTimeout(()=>saveNote().catch(e=>notify(e.message)),1800)
 }
 if(e.target.id==='mode')for(const key of ['live','file','participants','text'])$(key).hidden=e.target.value!==key
 if(e.target.type==='file'){
  voiceFile=null
  if($('preview')){$('preview').pause();$('preview').hidden=true}
 }
})
document.addEventListener('input',e=>{
 if(e.target.matches('#editor [name]')){
  dirty=true;clearTimeout(autoNoteTimer)
  autoNoteTimer=setTimeout(()=>saveNote().catch(e=>notify(e.message)),1800)
 }
 if(e.target.id==='note'&&page==='meeting')noteDraft=e.target.value
 if(e.target.id==='manual')roomDraft=e.target.value
 if(e.target.id==='askText')askDraft=e.target.value
 if(e.target.id==='noteFilter')$('noteList').innerHTML=noteList(e.target.value)
 if(e.target.id==='find')match=-1
})
document.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!dialog.open){e.preventDefault();go('search');return}
 if(e.isComposing||e.key!=='Enter')return
 if(e.target.id==='roomLink'&&$('joinForm')){e.preventDefault();document.querySelector('[data-action=join]').click();return}
 if(e.target.id==='askText'&&!e.shiftKey){e.preventDefault();document.querySelector('[data-action=askNow]').click();return}
 if(e.target.id==='query'||e.target.id==='find'){
  e.preventDefault()
  const action=e.target.id==='query'?'lookup':'find'
  document.querySelector('[data-action='+action+']').click()
 }
})
async function poll(){
 try{if(navigating)return;if(!state||page==='meeting'||floating&&!floating.closed||Date.now()-calendarChecked>5000&&['hub','calendar'].includes(page)||state.meetings.some(m=>busy(m))||state.reports.some(r=>r.phase==='整理中'))await refresh(!state);if(['hub','calendar'].includes(page)&&Date.now()-calendarChecked>5000)await updateCalendar()}
 catch(error){notify(error.message)}
 finally{setTimeout(poll,state?.recording?650:1800)}
}
document.addEventListener('submit',e=>e.preventDefault())
window.addEventListener('beforeunload',e=>{if(dirty||(noteDraft!==null&&noteDraft!==current()?.note)){e.preventDefault();e.returnValue=''}})
extension({act,saveNote,openCopy:async doc=>{await saveNote();const saved=await json('notes',doc);state.notes.unshift(saved);dialog.close();await act('openNote',String(saved.id))},openHit:id=>act('hit',id),binary:api,ownAudio:()=>voiceFile,resetAudio:()=>{stopRecord(false);voiceFile=null},json,go,popup,notify,button,escapeText,refresh,devicesView,read:()=>({page,mid,state}),render,showPane})
setInterval(pulse,320)
poll()


let probeTicket=0
function probeIssue(f){
 const url=f.audioURL.value.trim(),model=f.audioModel.value.trim()
 if(!url||!model)return '请填写服务地址和转写模型'
 try{const u=new URL(url)
  if(!['https:','wss:'].includes(u.protocol)&&!(u.protocol==='http:'&&u.hostname==='127.0.0.1'))return '请使用 HTTPS 或官方 WSS 地址'
  if(u.username||u.password||u.search||u.hash)return '地址不能含密钥、查询参数或片段'
  if(u.hostname==='openspeech.bytedance.com'&&!model.startsWith('volc.'))return '火山需要语音资源 ID，请检查服务预设'
 }catch{return '地址格式不正确，请重新选择服务'}
 if(!f.audioConsent.checked)return '请确认当前服务可接收试音数据'
 return ''
}
function resetProbe(e){
 if(!e.target.matches('#audioService,#probeClip,[name=audioURL],[name=audioToken],[name=audioAppId],[name=audioConsent],[name=audioModel],[name=cloudAudio]'))return
 ++probeTicket
 const out=$('audioResult'),f=$('config')?.elements
 if(!out||!f)return
 const issue=probeIssue(f)
 out.dataset.kind=issue?'warn':'info'
 out.textContent=issue||'配置已变更，请重新测试。未选择 WAV 时只检查连接。'
}
document.addEventListener('input',resetProbe)
document.addEventListener('change',resetProbe)

async function auditPanel30(op='view',extra={},tab='审核'){
 const room=mid,seq=++harnessSeq,esc=escapeText
 popup('Agent 审核记录','<div id="audit30">正在核对本场来源…</div>')
 const root=$('audit30')
 try{
  const data=await json('audit/'+room,{op,...extra})
  if(!root.isConnected||!dialog.open||seq!==harnessSeq||room!==mid)return
  const local=(title,act,id='')=>'<button type="button" class="link" data-review="'+act+'" value="'+esc(id)+'">'+esc(title)+'</button>'
  const time=x=>button(new Date(Math.max(0,x.start||0)/16).toISOString().slice(11,19),'agentSource',(x.m||room)+':'+x.id,'link')
  const card=(kind,title,detail,actions='')=>'<article><small>'+esc(kind)+'</small><strong>'+esc(title)+'</strong><div>'+esc(detail)+'</div><footer>'+actions+'</footer></article>'
  const policy=state.settings
  const sections={
   '审核':data.cards.map(x=>card(x.kind,x.label,x.value,time({...x,id:x.line})+
    (x.kind==='自动确认'?local('撤销确认','undoAuto',x.id):x.kind==='日程'&&x.event?local('移出日历','hide',x.id):x.note?button('打开笔记','agentDoc',x.note,'link'):button('核对','signal',x.id,'link')))),
   '事项':data.items.map(x=>card(x.kind+' · '+x.state,x.text,[x.owner,x.due].filter(Boolean).join(' · '),time(x))),
   '召回':[...data.history.map(x=>card('历史会议',x.title,x.text,time(x))),
    ...data.docs.map(x=>card('相关知识',x.title,x.excerpt,button('打开笔记','agentDoc',x.id,'link'))),
    ...data.tasks.map(x=>card('此前任务 · '+x.state,x.title,x.text,button('回到原话','agentSource',x.m+':'+x.id,'link'))),
    ...data.prior.map(x=>card('最近整理 · '+x.phase,current().title,x.body))],
   '记忆':data.memory.map((x,i)=>card(x.m===room?'本场记住的原话':'跨会议记忆',x.title,x.text,time(x)+local('取消记忆','forget',i))),
   '术语':data.fixes.map(x=>card('原话保留',x.corrected,x.text,time(x))),
   '执行历史':data.log.map(x=>card(x.created,x.step,x.detail))
  }
  root.innerHTML='<div class="row"><strong>'+(!policy.agent||state.paused?'已暂停':policy.suggestOnly?'仅建议':'自动审核')+'</strong>'+button('审核设置','auditSettings','','link')+local('重新审核','review')+local('重新分析','again')+button('自主规划','agentFlow','','soft')+'</div><p role="status">'+esc(data.message||'重新审核沿用已有提取结果。重新分析会按当前模型重新整理。')+'</p><div class="tabs30">'+Object.keys(sections).map(k=>local(k==='执行历史'?'处理日志':k+' '+sections[k].length,'tab',k)).join('')+'</div><div class="auditGrid"></div>'
  const render=k=>{
   tab=k
   root.querySelectorAll('.tabs30 button').forEach(b=>b.setAttribute('aria-pressed',String(b.value===k)))
   root.querySelector('.auditGrid').innerHTML=sections[k].join('')||'<p>'+esc(({记忆:'在自主任务的原话旁点「记住」，后续会议即可召回。',术语:'在知识笔记单独写一行「术语：误识别词=规范词」，命中后在此核对。',召回:'开启历史关联后，重新分析有相关资料的会议。'})[k]||'当前没有记录')+'</p>'
  }
  render(tab)
  root.onclick=async e=>{
   const b=e.target.closest('[data-review]');if(!b)return
   const a=b.dataset.review,v=b.value
   if(a==='tab')return render(v)
   b.disabled=true
   try{
    if(a==='again'){if(confirm('按当前模型重新整理纪要？')){await act('runAgent');dialog.close();notify('已提交整理')}return}
    if(a==='review')await auditPanel30(a,{},tab)
    else if(a==='forget'){const x=data.memory[Number(v)];await auditPanel30(a,{source:x.m,line:x.id},tab)}
    else{await json('signals/'+v,{op:a});await auditPanel30('view',{},tab)}
    await refresh()
   }catch(err){notify(err.message)}finally{b.disabled=false}
  }
 }catch(err){if(root.isConnected)root.textContent=err.message}
}

function clipPanel30(){
 const room=mid
 popup('音频片段','<p>选择 90 秒内的 WAV 或 FLAC，最多 40 MB。'+(state.settings.cloudAudio?'试转写会发送到已配置的云端。':'使用会议本地模型。')+'</p><input id="clipFile30" type="file" accept=".wav,.flac"><button id="try30">试转写</button><p role="status" id="clipStatus30"></p><label>发言人<input id="who30" maxlength="12"></label><label>核对文字<textarea rows="6" id="clipText30"></textarea></label><button class="primary" disabled id="write30">加入逐字稿</button>')
 const file=$('clipFile30'),out=$('clipStatus30'),text=$('clipText30'),run=$('try30'),write=$('write30'),who=$('who30')
 file.onchange=()=>{write.disabled=true;text.value='';out.textContent=''}
 run.onclick=async()=>{
  const f=file.files[0]
  if(!f||f.size>40*1024*1024)return out.textContent='请选择 40 MB 内的音频'
  const form=new FormData()
  for(const [k,v] of Object.entries({file:f,mode:'meeting',model:state.settings.asr,language:state.settings.language}))form.append(k,v)
  run.disabled=file.disabled=write.disabled=true;out.textContent='正在识别…'
  try{const r=await json('models/asr/preview',form);text.value=r.text;write.disabled=!r.text.trim();out.textContent=r.text?r.source+' · '+r.seconds+' 秒音频 · 耗时 '+r.elapsed+' 秒':'没有识别出发言'}
  catch(e){out.textContent=e.message}finally{run.disabled=file.disabled=false}
 }
 write.onclick=async()=>{
  if(!text.value.trim()||mid!==room)return
  write.disabled=true
  try{await json('room/'+room+'/line',{text:(who.value.trim()?who.value.trim()+'：':'')+text.value.trim().replace(/[\r\n]+/g,' ')});dialog.close();await refresh()}
  catch(e){out.textContent=e.message;write.disabled=false}
 }
}

async function chapterPanel30(generate){
 const id=mid
 popup('章节与要点','<p id="chapterWait30">'+(generate?'正在逐段分析，完成后保存…':'正在索引原话…')+'</p>')
 const wait=$('chapterWait30')
 try{
  const d=await json('chapters',{kind:'meeting',id,generate})
  if(!wait.isConnected||!dialog.open||id!==mid)return
  const point=x=>{const [line,t]=d.sources[x.index];return '<p>'+button(new Date(t*1000).toISOString().slice(11,19),'agentSource',mid+':'+line,'link')+escapeText(x.text)+'</p>'}
  popup('章节与要点',button('放大 / 还原','expandMap30')+button('用当前模型重新生成','enrich30','','soft')+
   '<section class="branchMap"><small>'+(d.model?'模型整理 · 请核对原话':'本地摘录 · 点击时间核对')+'</small><p>'+escapeText(d.overview)+'</p><strong>核心要点</strong>'+
   d.highlights.map(point).join('')+(d.decisions.length?'<strong>决策原句 · 请核对</strong>'+d.decisions.map(point).join(''):'')+d.chapters.map((ch,i)=>'<details '+(!i?'open':'')+'><summary>'+escapeText(ch.title)+' · '+ch.points.length+'</summary>'+ch.points.map(point).join('')+'</details>').join('')+'</section>')
 }catch(e){wait.textContent=e.message}
}
