import {renderCanvas,closeCanvas,markdown as viewMD} from './workspace.js'
let api,trail=[],last='',returning=false,seen='',watchKey='',cache=null,clip='',requestId=0
const $=id=>document.getElementById(id)
const esc=x=>api.escapeText(x),b=(...x)=>api.button(...x)
const names={hub:'首页',library:'会议库',calendar:'日程',video:'视频笔记',notes:'笔记与知识',board:'工作台',voice:'语音与声纹',settings:'设置',meeting:'会议',search:'跨会检索'}
const stateMap={lobby:'已返回会议首页',live:'会中信号',running:'运行中',absent:'未运行',possible:'疑似通话',reconnect:'正在重连',ended:'会议结束',waiting:'等候准入'}
const opt=(v,t,current)=>'<option value="'+esc(v)+'" '+(current===v?'selected':'')+'>'+esc(t)+'</option>'
function appearance(){
 document.body.classList.toggle('day',localStorage.echoDay==='1')
 document.body.classList.toggle('rail',localStorage.echoRail==='1')
 document.documentElement.style.setProperty('--size',(Number(localStorage.echoSize)||14)+'px')
}
export function extension(ctx){
 api=ctx;appearance()
 $('dialog').addEventListener('close',()=>{requestId++;closeCanvas()})
 document.addEventListener('keydown',e=>{
 if(e.key.toLowerCase()==='k'&&e.ctrlKey&&!$('dialog').open){e.preventDefault();api.go('search')}
 })
 document.addEventListener('input',e=>{
 if(e.target.id==='processFind'){
  const s=e.target.value.trim().toLowerCase()
  const list=$('processList')
  const rank=a=>!s?0:a.name===s||a.name===s+'.exe'?0:a.name.startsWith(s)?1:a.name.includes(s)?2:a.path.toLowerCase().includes(s)?3:4
  const matches=apps.filter(a=>rank(a)<4).sort((a,b)=>rank(a)-rank(b))
  list.innerHTML=processRows(matches)
 }
 })
 document.addEventListener('change',e=>{
 if(e.target.id==='ruleMode')$('autoTracks').hidden=e.target.value!=='auto'
 })
}
export function toolbar(page,m,s){
 let key=page+'|'+(m?.id||'')
 if(page==='hub')trail=[]
 else if(last&&last!==key&&!returning)trail.push(last)
 last=key;returning=false
 document.body.classList.toggle('simple30',localStorage.echoMode==='simple')
 $('toolbar').innerHTML=(page!=='hub'?b('←','back11','','link')+b('首页','hub','','link')+' / ':'')+'<strong>'+esc(m?.title||names[page])+'</strong><span class="fill11"></span>'+b('搜索会议　Ctrl K','search')+b('智能画布','canvas',m?.id||'','soft')+b('问回声','agentCenter','','soft')+'<button data-action="mode30" class="switch23" aria-label="切换简单或生动布局"><span>简单</span><span>生动</span></button>'+b('速记','capture19','','soft')+b('Aa '+(localStorage.echoSize||14),'appearance')+b(document.body.classList.contains('day')?'夜间':'日间','day11')
}
export function afterPage(page,m,s,markdown){
 if(page==='meeting'&&m){
 insights12(m.id).catch(()=>{})
 const report=s.reports.find(x=>x.mid===m.id),summary=document.querySelector('.summary')
 if(report&&summary){summary.id='summary11';markdown('summary11',report.body)}
 }
 if(page==='settings'){
  showPacks()
  const field=$('reviewAsr')
  if(field)api.json('models/asr').then(x=>{if(field===$('reviewAsr'))field.innerHTML=opt('','跟随本地会议模型',s.settings.reviewAsr)+x.items.filter(m=>m.state==='ready'||m.id===s.settings.reviewAsr).map(m=>opt(m.id,m.name,s.settings.reviewAsr)).join('')}).catch(()=>{})
 }
 if(page==='voice'){
 const title=$('legacy').querySelector('.voiceDesk + header')
 if(title)title.insertAdjacentHTML('afterend','<div class="tips11">'+b("本人拟声与代答","coLive","","soft")+'　录制参考台词　“大家好，我们先核对本周交付进度。第二批二十四台设备，周三下午三点送达。如果计划有变化，请提前告诉我。”</div>')
 }
}
let busy=false
let checking=false,lastCheck=0
const dismissed=new Set()
async function checkCall(){
 if(checking||Date.now()-lastCheck<1000)return
 checking=true
 lastCheck=Date.now()
 try{
  const list=await api.json('detections')
  const next=list.find(x=>!dismissed.has(x.id)&&(!x.mid||x.mid!==api.read().mid))
  let box=$('activeCall')
  if(!next){box?.remove();return}
  if(box?.dataset.notice===next.id)return
  box?.remove()
  if(document.querySelector('dialog[open]'))return
  box=document.createElement('article')
  box.id='activeCall'
  box.dataset.notice=next.id
  box.setAttribute('role','status')
  box.innerHTML='<small>'+(next.mid?'正在自动记录':'检测到正在进行的会议')+'</small><h2>'+esc(next.name)+'</h2><div class="row">'+
   (next.mid?b('查看会议','meeting',next.mid,'primary'):b('进入会议','monitorRoom',next.key,'primary'))+'<button type="button" class="link">暂不提醒</button></div>'
  box.addEventListener('click',e=>{
   if(!e.target.closest('button'))return
   dismissed.add(next.id)
   if(dismissed.size>100)dismissed.delete(dismissed.values().next().value)
   box.remove()
  })
  document.body.append(box)
 }catch{$('activeCall')?.remove()}finally{checking=false}
}
export async function pulse(){
 if(api)checkCall()
 if(!api||busy)return
 const {page,mid,state}=api.read()
 if(!state?.recording){$('cancelBanner')?.remove();return}
 busy=true
 try{
 const d=await api.json('pulse')
 if(d.grant){
  let banner=$('cancelBanner')
  if(!banner){banner=document.createElement('div');banner.id='cancelBanner';banner.setAttribute('role','alert')}
  const scope=$('dialog').open?$('dialog'):document.body
  if(banner.parentElement!==scope)scope.append(banner)
  if(banner.dataset.pending!==String(d.grant.pending)){banner.dataset.pending=String(d.grant.pending);banner.innerHTML=(d.grant.pending?'即将输出代答':'已授权本场一次代答')+b('立即取消','cancelOwn','','soft')}
 }else $('cancelBanner')?.remove()
 if(api.read().mid!==mid||d.mid!==mid||!$('pulse11'))return
 $('pulse11').textContent=d.waiting&&api.read().state.connection?.phase!=='gap'?'通话暂时中断，正在等待原会议恢复…':Object.values(d.recovering).join(' ')||(d.lag>1?'后台还有 '+d.lag+' 段音频正在识别':'')
 }catch{}finally{busy=false}
}
async function detect(){
 let x=cache=await api.json('watch')
 x.apps.sort((a,b)=>Number(b.signal!=='absent')-Number(a.signal!=='absent')||Number(b.installed)-Number(a.installed))
 api.popup('检测会议','<div class="row between"><p>默认先提醒，授权后才会录音。</p>'+b('从正在运行的软件添加','chooseApp','','primary')+b('刷新','detect')+'</div><div class="rulebox">'+x.apps.map(r=>'<div class="rule"><div class="fill11"><b>'+esc(r.name)+'</b><small>'+esc(r.custom?(r.signal==='live'?'应用窗口存在':r.signal==='running'?'仅后台驻留':'进程未运行'):((r.signal==='absent'&&r.installed?'已安装 · 未启动':stateMap[r.signal])+(r.exe?' · '+r.exe:'')))+' · '+({ask:'询问',off:'已关闭',auto:'已授权自动录音'}[r.mode])+'</small></div>'+
 (r.mid?b('返回会议','meeting',r.mid):['running','possible','live'].includes(r.signal)?b('开始记录','monitorRoom',r.key,'soft'):'')+b('触发规则','rule',r.key)+(r.custom?b('移除','delRule',r.key):'')+'</div>').join('')+'</div><div class="row"><label class="fill11">重连等待时间（秒）<input type="number" min="15" max="900" id="grace" value="'+x.grace+'"></label>'+b('保存等待时间','saveGrace')+'</div><small>暂时断网时暂停采集，重连后续写。确认软件退出或会中窗口关闭后立即整理，同号重入新建记录。手动暂停会保留。</small><p class="warn">'+esc(x.problem)+'</p><details><summary>最近触发记录</summary>'+x.events.map(v=>'<p>'+esc(v.at+' · '+v.detail)+'</p>').join('')+'</details>')
}
let apps=[]
function processRows(entries){
 return entries.map(a=>'<div class="rule"><div class="fill11"><strong>'+esc(a.name)+'</strong> <small>'+esc(a.path)+'</small></div>'+b('添加','rule',a.key,'soft')+'</div>').join('')||'<p class="muted">未找到运行中的程序。请启动后刷新列表。</p>'
}
async function pick(){
 apps=await api.json('running')
 api.popup('选择正在运行的软件','<p>按程序路径识别。选中后可选择提醒或自动记录，程序退出或窗口关闭后自动结束，重新进入会新建记录。</p><input id="processFind" placeholder="输入程序名，如 Zoom、Wemeet…" aria-label="搜索运行中的软件"><div id="processList">'+processRows(apps)+'</div>'+b('刷新列表','chooseApp')+b('返回','detect'))
 $('processFind').focus()
}
async function rule(id){
 const r=cache?.apps.find(a=>a.key===id)||apps.find(a=>a.key===id)
 if(!r)throw Error('请重新选择应用')
 const devices=await api.json('devices').catch(()=>[])
 const custom=id.startsWith('exe-')
 api.popup('触发规则 · '+esc(r.name),'<form id="rule11">'+(r.path?'<small style="overflow-wrap:anywhere">'+esc(r.path)+'</small>':'')+'<p>'+(custom?'应用窗口存在时触发，仅后台驻留不触发。窗口消失后暂停采集，连续两次确认即结束。浏览器、聊天软件建议选择提醒。':'只有连续检测到会中窗口或通话控件才触发。仅打开客户端不会自动录制。退出或关闭会中窗口后自动结束，同号再入另建记录。')+'</p><label>触发后<select name="mode" id="ruleMode">'+[['ask','提醒我确认'],['auto','自动开始录音和转写'],['off','关闭此规则']].map(([v,t])=>opt(v,t,r.mode||'ask')).join('')+'</select></label><div id="autoTracks" '+(r.mode==='auto'?'':'hidden')+'>'+'<details><summary>录音设备 · 默认跟随系统</summary>'+api.devicesView(devices)+'</details><p>系统回放包含整台设备的声音，可能包含其他应用的内容。授权会持续生效，直到关闭规则。默认跟随系统切换，手动指定的设备保持固定。</p><label class="row"><input type="checkbox" name="consent">我已获准为该应用的会议自动录音</label></div></form>'+(r.mid?'<p class="warn">修改规则将结束当前自动记录。</p>':'')+b('返回检测','detect')+(custom?b('重新选择','chooseApp'):'')+b('保存触发规则','saveRule',id,'primary'))
 if(r.mode==='auto')for(const k of ['mic','system'])$('rule11').elements[k].value=''
 for(let [track,info] of Object.entries(r.tracks||{})){
  const dev=devices.find(d=>d.name===info.name&&d.loop===(track==='system'))
  if(info.default)$('rule11').elements[track].value='default'
  else if(dev)$('rule11').elements[track].value=dev.id
 }
}
function tip(text){
 const zone=$('canvasHint')
 if(zone)zone.textContent=text
 else api.notify(text)
}
async function canvas(id){
 const {state}=api.read(),meet=state.meetings.find(a=>a.id===id)||state.meetings[0]
 if(!meet)return api.popup('智能画布','<p>先导入一份逐字稿、音频或开始会议。</p>'+b('导入会议','new','','primary'))
 api.popup('智能画布','<div class="row"><select aria-label="选择会议" id="canvasMid">'+state.meetings.map(m=>opt(m.id,m.title,meet.id)).join('')+'</select><select aria-label="提示位置" id="bubblePlace">'+[['near','结果上方'],['top','画布顶部'],['side','材料栏内']].map(([v,t])=>opt(v,t,localStorage.bubblePlace||'near')).join('')+'</select></div><div id="hintTop"></div><div class="row"><input id="intent" class="fill11" placeholder="按负责人或议题整理原话">'+b('生成画布','makeCanvas','','primary')+'</div><div class="row">'+['按发言人','只看风险','只看待办'].map(t=>b(t,'makeCanvas',t,'link')).join('')+'</div><div id="hintNear"><p id="canvasHint" role="status"></p></div><div class="row" id="pager"></div><div id="composition"></div><div id="hintSide"></div>')
 $('bubblePlace').onchange=()=>{
 const pos=$('bubblePlace').value
 localStorage.bubblePlace=pos
 $({top:'hintTop',side:'hintSide',near:'hintNear'}[pos]).append($('canvasHint'))
 }
 $('bubblePlace').onchange()
 $('canvasMid').onchange=()=>make('')
 return make('')
}
let canvasData
async function make(goal,offset=0,keyword=''){
 const run=++requestId
 const mid=$('canvasMid').value
 if(goal)$('intent').value=goal
 closeCanvas();$('pager').innerHTML=''
 tip('正在整理会议证据…')
 try{
 const d=await api.json('canvas',{mid,q:$('intent').value,offset,keyword})
 if(run!==requestId||!$('composition'))return
 canvasData={...d,mid,keyword}
 renderCanvas(d,async ({name,context})=>{
  if(run!==requestId)return
  if(name==='error')return tip(context.message)
  if(name==='filter')return make('',0,String(context.query||'').trim())
  if(name==='collect'){
   const out=await api.json('canvas/apply',{surface:d.surface,intent:'collect',values:context.values})
   tip(out.message)
   return out.message
  }
  if(!Number.isInteger(context.line))return
  if(name==='trail'||name==='linked'){
    const intent=name==='trail'?'trail14':'signal'
    const key=Number(context.key)
    if(!Number.isInteger(key))return
    await extras(intent,String(key))
    closeCanvas()
    return
  }
  if(name==='source'){ $('dialog').close();document.querySelector('#toolbar')?.focus();await api.openHit(mid+':'+context.line);return }
  if(!['note','task','star'].includes(name))return
  await extras('applyCanvas',name+':'+context.line)
  return $('canvasHint')?.textContent
 })
 $('pager').innerHTML=(offset?b('上一页','pageCanvas',Math.max(0,offset-32),'link'):'')+(offset+d.limit<d.count?b('下一页','pageCanvas',offset+d.limit,'soft'):'')
 tip(d.source+' · '+d.shown+' 条入图 · 匹配 '+d.count+' 条 · 第 '+(1+Math.floor(offset/32))+' 页'+(d.added?' · 新增 '+d.added+' 条发言，可重新生成':''))
 }catch(e){if(run===requestId)tip(e.message)}
}
export async function extras(a,id,el){
 const {state,mid,page}=api.read(),json=api.json
 switch(a){
 case 'choose12':$('modelFile12').click();break
 case 'reload12':await showPacks();break
 case 'download12':await json('packs',{key:id,source:$('speechSource12')?.value||'auto'});await showPacks();break
 case 'useQwen':document.querySelector('.configTabs [data-id="0"]').click();$('provider').value='bundled';$('provider').dispatchEvent(new Event('change',{bubbles:true}));api.notify('已选择本地 Qwen，请保存设置');break
 case 'moreASR':$('catalog').scrollIntoView({behavior:'smooth'});break
 case 'back11':{
  const [k,v]=(trail.pop()||'hub|').split('|');returning=true;await api.go(k,v);break}
 case 'rail':localStorage.echoRail=document.body.classList.contains('rail')?'0':'1';appearance();break
 case 'mode30':localStorage.echoMode=document.body.classList.contains('simple30')?'vivid':'simple';toolbar(page,state.meetings.find(m=>m.id===mid));api.notify('已切换到'+(localStorage.echoMode==='simple'?'简单':'生动')+'模式');break
 case 'day11':localStorage.echoDay=document.body.classList.contains('day')?'0':'1';appearance();toolbar(page,state.meetings.find(m=>m.id===mid));break
 case 'appearance':api.popup('外观与字体','<h3>主题</h3>'+b('切换日间 / 夜间','day11')+'<h3>界面字号</h3><div class="row">'+[12,13,14,15,16,18].map(n=>b(n+' px','font11',n)).join('')+'</div>');break
 case 'font11':localStorage.echoSize=id;appearance();toolbar(page,state.meetings.find(m=>m.id===mid));$('dialog').close();break
 case 'detect':await detect();break
 case 'chooseApp':await pick();break
 case 'rule':await rule(id);break
 case 'saveGrace':await json('watch',{grace:+$('grace').value});await detect();break
 case 'saveRule':await json('watch',{...Object.fromEntries(new FormData($('rule11'))),consent:$('rule11').elements.consent.checked,key:id});await detect();break
 case 'delRule':await json('watch',{key:id,mode:'remove'});await detect();break
 case 'ignoreSignal':await json('watch',{ignore:id});break
 case 'pickRoom':
 case 'monitorRoom':{
  const x=await json('watch'),r=x.apps.find(e=>e.key===id)
  if(!r)throw Error('检测信息已变化')
  if(r.mid){await api.go('meeting',r.mid);break}
  if(!['live','possible','running'].includes(r.signal))throw Error('通话状态已变化，请重新检测')
  const choice=a==='pickRoom'?$('pendingRoom').value:''
  const data=await json('join',{title:r.name+' '+new Date().toLocaleTimeString(),watch:id,selected:choice==='new'?'':choice,new:choice==='new',url:''})
  if(data.choices){
   api.popup('选择要接续的会议','<p>'+esc(r.name)+' 有多场待入会议。选择对应预约可保留已写的笔记。</p><label>会议记录<select id="pendingRoom">'+data.choices.map(c=>opt(c.id,c.title+' · '+c.created.slice(11,16),'')).join('')+opt('new','单独新建会议','')+'</select></label>'+b('下一步，确认录音','pickRoom',id,'primary'))
   break
  }
  await api.go('meeting',data.id);watchKey={id,mid:data.id}
  document.querySelector('[data-action="recordRoom"]')?.click();break}
 case 'beginRoom':if(watchKey?.mid===api.read().mid&&$('capture')&&!$('capture').elements.watch){let h=document.createElement('input');h.type='hidden';h.value=watchKey.id;h.name='watch';$('capture').append(h)}return false
 case 'quickSave':{
  const txt=$('quickNote').value.trim();if(!txt)throw Error('请输入笔记')
  await json('notes',{title:txt.slice(0,24),body:txt});localStorage.removeItem('echo.pad');await api.go('notes');break}
 case 'canvas':await canvas(id);break
 case 'pageCanvas':await make('',Number(id),canvasData.keyword);break
 case 'makeCanvas':await make(id);break
 case 'applyCanvas':{
  const [intent,line]=id.split(':')
  if(intent==='note'&&page==='meeting'&&$('note')&&$('note').value!==state.meetings.find(m=>m.id===mid)?.note)throw Error('请先保存当前会议笔记')
  const out=await json('canvas/apply',{intent,line,surface:canvasData.surface});tip(out.message)
  if(page==='hub'||page==='board')await api.refresh()
  if(intent==='note'&&page==='meeting'&&mid===canvasData.mid){const s=await json('state?id='+mid);$('note').value=s.meetings.find(m=>m.id===mid).note;$('note').dispatchEvent(new Event('input',{bubbles:true}))}
  break}
 case 'brief':await brief12();break
 case 'context12':await brief12(id);break
 case 'knowledge12':await kb12();break
 case 'forget12':await json('knowledge',{id,share:false});await api.refresh();await kb12();break
 case 'find12':{
  const q=$('libraryAsk12').value
  const x=await json('knowledge?q='+encodeURIComponent(q))
  if($('libList12'))$('libList12').innerHTML=libraryRows(x.items)||'<p>没找到相关资料，换一个项目或主题试试。</p>'
  break}
 case 'allSignals':{
   const items=state.signals
   api.popup('会议联动','<div class="routeTabs13" role="group" aria-label="联动类型"></div><div class="routes13"></div>')
   const tabs=document.querySelector('#dialog .routeTabs13'),box=document.querySelector('#dialog .routes13')
   for(const [category,pattern] of [['全部',/.*/],['资料',/资料/],['日程',/日程|改期|取消|变更/],['任务',/进度|任务/]]){
     const list=items.filter(x=>pattern.test(x.kind))
     if(!list.length&&category!=='全部')continue
     const chip=document.createElement('button')
     chip.textContent=category+' '+list.length
     tabs.append(chip)
     chip.onclick=()=>{
       for(const t of tabs.children)t.setAttribute('aria-pressed',String(t===chip))
       box.innerHTML=list.map(s=>{
         const action=s.kind==='自动确认'?'撤销确认':s.kind==='任务调整'?'核对调整':s.kind==='已调整任务'?'查看轨迹':s.note?'打开文档':s.operation?'核对变更':s.kind==='变更待核对'?'查看日历':s.event?'查看日程':s.kind.includes('进度')?'核对进度':'安排日程'
         const value=s.operation?(s.original_due.slice(0,16).replace('T',' ')+' → '+(s.operation==='cancel'?'取消':s.value.slice(0,16).replace('T',' ')||'待确认')):s.value.replace('T',' ')
         return '<article class="routeCard"><div class="row between"><span class="tag">'+esc(s.kind)+'</span><small>'+esc(s.note?'来自已共享笔记':value)+'</small></div><h3>'+esc(s.label)+'</h3>'+(s.note?'<blockquote>'+esc(s.value)+'</blockquote>':'')+'<p>'+esc(s.text)+'</p><div class="row">'+b(action,'signal',s.id,'soft')+b('原话','hit',s.mid+':'+s.line,'link')+(s.applied?'':b(s.event?'移出日历':'忽略','hideSignal',s.id,'link'))+'</div></article>'
       }).join('')||'<p>暂时没有需要处理的联动信息。</p>'
     }
     if(category==='全部')chip.click()
   }
   break}
 case 'trail14':{
   const data=await json('item/'+id+'/history'),t=data.item
   const events=data.events.map(e=>'<article><div class="row between"><strong>'+esc(e.kind)+'</strong><span class="tag">'+esc(e.value||e.speaker||'未识别')+'</span></div><p>'+esc(e.text)+'</p><div class="row between"><small>'+esc(e.created.slice(0,10))+' · '+esc(e.title)+'</small>'+b('定位发言','hit',e.m+':'+e.id,'link')+(e.kind==='任务调整'?b('核对调整','signal',e.card,'soft'):'')+'</div></article>').join('')
   api.popup('任务轨迹','<h3>'+esc(t.text)+'</h3><p>'+esc([t.owner||'未指定',t.due||'期限待定',t.state].join(' · '))+'</p><section class="taskTrail14">'+events+'</section>')
   break}
 case 'applyTask14':{
   const key=$('target14')?.value
   const selected=$('target14')?.selectedOptions[0]
   const before=selected?.dataset.before?JSON.parse(selected.dataset.before):null
   if($('target14')&&!key)throw Error('请先选择原任务')
   await json('signals/'+id,{op:'applyTask',target:key,before})
   $('dialog').close();await api.refresh();api.notify('任务已更新，可在工作台查看轨迹')
   break}
 case 'signal':{
   const s=await json('signals/'+id)
   if(s.kind==='自动确认'){
     await json('signals/'+id,{op:'undoAuto'})
     $('dialog').close();await api.refresh();api.notify('已改回待核对');break
   }
   if(s.kind==='已调整任务'){await extras('trail14',s.target);break}
   if(s.kind==='任务调整'){
     const title='核对任务调整'
     const list=state.items.filter(x=>x.kind==='待办'&&['待核对','已确认'].includes(x.state))
     const chooser=s.target?'<h3>'+esc(s.old_text)+'</h3>':'<label>未找到唯一对应的任务<select id="target14"><option value="">请选择原任务</option>'+list.map(x=>'<option value="'+x.id+'" data-before="'+esc(JSON.stringify([x.text,x.owner,x.due,x.state]))+'">'+esc(x.title+' · '+x.text)+'</option>').join('')+'</select></label>'
     api.popup(title,chooser+'<div id="change14"></div><blockquote>'+esc(s.text)+'</blockquote><small>确认后更新工作台负责人和期限，保留原始发言，不通知其他人。</small><div class="row">'+b('保留原安排','hideSignal',id)+b('确认调整','applyTask14',id,'primary')+'</div>')
     const preview=()=>{
       const item=s.target?{owner:s.old_owner,due:s.old_due}:list.find(t=>String(t.id)===$('target14').value)
       const row=(label,old,next)=>'<div class="row"><small>'+label+'</small><span>'+esc(old||'待确认')+'</span><span>→</span><strong>'+esc(next||old||'待确认')+'</strong></div>'
       $('change14').innerHTML=row('负责人',item?.owner,s.new_owner)+row('期限',item?.due,s.new_due)
     }
     if($('target14'))$('target14').onchange=preview
     preview();break}
   if(s.note){
     $('dialog').close()
     await api.act('openNote',String(s.note))
     const input=$('note'),quote=s.value.replace(/^…|…$/g,'')
     if(input&&quote){const pos=input.value.indexOf(quote);if(pos>=0){
       input.focus();input.setSelectionRange(pos,pos+quote.length)
       const prefix=input.value.slice(0,pos)
       const lines=prefix.split('\n').length-1
       input.scrollTop=Math.max(0,lines*(parseFloat(getComputedStyle(input).lineHeight)||24)-input.clientHeight/3)
     }}
     break}
   if(s.kind==='变更待核对'){await api.go('calendar');break}
   if(s.operation){
    const cancel=s.operation==='cancel'
    api.popup(cancel?'确认取消日程':'核对改期','<h3>'+esc(s.label)+'</h3><blockquote>'+esc(s.text)+'</blockquote><p>原定 '+esc(s.original_due.slice(0,16).replace('T',' '))+'</p>'+(cancel?'':'<label>改至<input type="datetime-local" id="changeWhen" value="'+esc(s.value.slice(0,16))+'"></label>')+'<p class="muted">只更新本机日历，不通知其他人，不自动加入会议。</p><div class="row">'+b('保留原安排','hideSignal',s.id)+b(cancel?'确认取消':'确认改期','approveSignal',s.id,cancel?'danger':'primary')+'</div>')
    break}
   if(s.event){$('dialog').close();await api.act('calendar',s.value);break}
   if(s.kind.includes('进度')){
     const list=state.items.filter(x=>x.kind==='待办'&&x.state!=='已忽略')
     api.popup('核对进度','<strong>'+esc(s.value)+'</strong><p>'+esc(s.text)+'</p><label>关联工作台任务<select id="routeTask"><option value="">选择任务</option>'+list.map(x=>opt(x.id,x.title+' · '+x.text,s.target)).join('')+'</select></label><p>进度作为原话证据附在任务上，完成状态仍由你确认。</p>'+b('关联任务','linkSignal',id,'primary')+b('查看工作台','board'))
   }else{
     api.popup('安排日程','<p>'+esc(s.text)+'</p><label>标题<input id="routeTitle" value="'+esc(s.label)+'"></label><label>电脑本地时间<input type="datetime-local" id="routeWhen" value="'+esc(s.value.slice(0,16))+'"></label><p>仅记入本机日历，不打开链接或加入会议。</p>'+b('记入日历','saveSignal',id,'primary'))
   }
   break}
 case 'approveSignal':{
   const due=$('changeWhen')?.value
   await json('signals/'+id,{op:'approve',due})
   $('dialog').close();await api.refresh();api.notify(due?'已更新原日程':'已取消本机日程')
   break}
 case 'hideSignal':case 'linkSignal':case 'saveSignal':{
   const payload=a==='hideSignal'?{op:'hide'}:a==='linkSignal'?{op:'link',target:$('routeTask').value}:{op:'save',title:$('routeTitle').value,due:$('routeWhen').value}
   await json('signals/'+id,payload);$('dialog').close();await api.refresh();api.notify(a==='saveSignal'?'已记入本机日历':a==='linkSignal'?'工作台进度已更新':'已移除');break}
 case 'reading23':await json('review/'+id,{op:'reading'});await reviewUI(id);break
 case 'review12':await reviewUI(id||mid);break
 case 'adopt12':case 'rerun12':case 'fix12':{
   const data={op:a==='rerun12'?'start':a==='adopt12'?'adopt':'name',stamp:revision12.stamp}
   if(a==='fix12'){data.name=$('person12').value;data.line=Number($('sentence12').value);data.group=$('group12').checked}
   if(a==='adopt12'&&!confirm('采用候选稿并根据原话重建待核对事项？原始逐字稿仍可查看。'))break
   await json('review/'+id,data);await api.refresh();await reviewUI(id);break}
 case 'readOffice':{
   await api.saveNote()
   api.popup('导入文档','<p>创建可编辑的私人笔记副本，保留正文、表格和章节。原文件保持不变。</p><input id="docFile" type="file" accept=".docx,.xlsx,.pptx,.doc,.xls,.ppt,.csv,.tsv,.md,.markdown,.html,.htm,.txt,.rtf,.pdf"><p id="docStage">Word、Excel、PowerPoint、PDF、HTML、Markdown、RTF、CSV，单个文件最大 24 MB。</p><small>只提取内容，不执行宏或计算公式。旧版文档可能漏掉复杂版式，请在保存前核对。</small>')
   const file=$('docFile')
   file.onchange=async()=>{
     if(!file.files.length)return
     const data=new FormData();data.set('file',file.files[0]);file.disabled=true;$('docStage').textContent='在本机读取…'
     try{const copy=await api.json('document/read',data);if(file===$('docFile')&&$('dialog').open)documentView(copy,true)}
     catch(e){if(file===$('docFile')){$('docStage').textContent=e.message;file.disabled=false}}
   }
   break}
 case 'showOffice':documentView(id?{title:state.meetings.find(m=>m.id===id)?.title||'会议纪要',body:state.reports.find(r=>r.mid===id)?.body||''}:{title:$('noteTitle').value,body:$('note').value});break
 case 'copyOffice':await api.openCopy(activeDoc);break
 case 'exportOffice':{
   const doc=activeDoc
   const r=await api.binary('document/export',{...doc,format:id})
   const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download=(doc.title||'会议记录').replace(/[\\/:*?"<>|]/g,'_').slice(0,90)+'.'+id
   a.click();setTimeout(()=>URL.revokeObjectURL(a.href),15000);break}
 case 'coLive':await assistantUI(id);break
 case 'draftOwn':{
    const [meeting,key]=id.split(':')
    await assistantUI(meeting,key)
    break
 }
 case 'enrollOwn':{
  if(!$('ownConsent').checked||!api.ownAudio())throw new Error('请独立录制本人台词并授权')
  const f=new FormData();f.set('file',api.ownAudio());f.set('consent','own-local')
  await json('enroll',f);await assistantUI(id);break}
 case 'dismissOwn':if(confirm('撤销授权并删除本人拟声样本？')){await json('assistant',{op:'revoke'});await assistantUI(id)}break
 case 'cancelOwn':await json('assistant',{op:'cancel'});$('cancelBanner')?.remove();if($('ownStatus')?.isConnected&&$('dialog').open)await assistantUI(id);break
 case 'sampleOwn':case 'armOwn':{
  const data={op:a==='armOwn'?'arm':'sample',mid:id,alias:$('myAlias').value,question:$('ownQ').value,answer:$('ownA').value,route:$('ownRoute').value,asker:$('ownAsker').value,consent:$('ownAuto').checked,preview:$('preview').dataset.id}
  if(!data.answer.trim())throw new Error('请填写准备回复的原话')
  if(a==='armOwn'&&!data.preview)throw new Error('请先合成并试听通过回听的原话')
  $('ownStatus').textContent=a==='armOwn'?'正在核对批准的原话…':'正在本机合成并回听，最多尝试 3 次…'
  try{
   const anchor=$('preview');const resp=await api.binary('assistant',data)
   if(anchor!==$('preview')||!$('dialog').open){if(a==='armOwn')await json('assistant',{op:'cancel'});break}
   if(a==='armOwn')await assistantUI(id)
   else if($('preview')&&$('dialog').open){URL.revokeObjectURL($('preview').src);$('preview').dataset.id=resp.headers.get('X-Preview');$('preview').src=URL.createObjectURL(await resp.blob());$('preview').hidden=false;$('ownStatus').textContent=$('preview').dataset.id?'回听逐字匹配，请在会议静音时试听并核实':'仅供试听 · 云端不可用时改用 Windows 声音，或回听未通过，无法代答。请改用短句或重录参考声音。'}
  }catch(e){if($('ownStatus'))$('ownStatus').textContent=e.message}
  break}
 case 'agentCenter':{
  const log=await json('activity')
  api.popup('会议 Agent','<p>会后整理、提取待办、关联历史、归档至笔记</p>'+b('本人拟声与会中代答','coLive','','soft')+b('配置模型和自动化','settings')+'<h3>最近运行</h3>'+state.reports.slice(0,10).map(r=>'<p>'+b(state.meetings.find(m=>m.id===r.mid)?.title||'会议','meeting',r.mid,'link')+' · '+esc(r.phase)+'</p>').join('')+log.map(r=>'<p>'+esc(r.title+' · '+r.kind+' · '+r.summary)+'</p>').join(''));break}
 case 'starLine':await json('marks',{line:id});api.notify('已收藏发言');break
 case 'stars':case 'unstar':{
  const marks=await json('marks',a==='unstar'?{line:id,remove:true}:undefined)
  api.popup('发言收藏',marks.map(x=>'<article><strong>'+esc(x.title)+'</strong><p>'+esc(x.text)+'</p>'+b('定位','hit',x.m+':'+x.id,'link')+b('移除','unstar',x.id,'link')+'</article>').join('')||'<p>可在逐字稿中收藏发言。</p>');break}
 default:return false
 }
 return true
}


let packsTimer
async function showPacks(){
 clearTimeout(packsTimer)
 const box=$('packs12')
 if(!box)return
 try{
  let x=await api.json('packs')
  if(box!==$('packs12'))return
  box.innerHTML='<h2>语音与声纹组件</h2><p>首次本地转写安装 SenseVoice。多人会议再安装声纹与分离。已内置 Silero VAD。云端转写无需下载模型。</p>'+
  '<label>SenseVoice 下载源<select id="speechSource12" '+(x.busy?'disabled':'')+'><option value="auto">自动 · 优先魔搭，失败后切换</option><option value="china">仅魔搭 · 两个模型仓库</option><option value="global">Hugging Face 与 HF Mirror</option></select></label>'+
  x.items.filter(m=>!['whisper','qwen','vad'].includes(m.id)).map(m=>'<div class="rule"><div class="fill11">'+esc(m.name)+'<small>'+Math.round(m.size/1048576)+' MB · '+(m.ready?'可用':'未安装')+'</small></div>'+
  (m.ready?'':m.id==='voice'?b('导入拟声包','choose12'):x.busy?'':b('下载','download12',m.id,'soft'))+'</div>').join('')+
  '<div class="row"><input id="modelFile12" type="file" accept=".echomodel" hidden>'+b('导入离线包','choose12')+b('刷新状态','reload12')+'</div><small id="packState12">'+esc(x.status||'文件仅在本机校验，安装完成后可选择模型。')+'</small>'+(x.busy?'<progress max="100" value="'+x.progress+'"></progress>':'')
  const src=$('speechSource12')
  src.value=localStorage.echoSpeechSource||'auto'
  src.onchange=()=>{localStorage.echoSpeechSource=src.value}
  if(x.busy)packsTimer=setTimeout(showPacks,1000)
  else window.dispatchEvent(new Event('echo-models'))
 }catch(e){box.textContent=e.message}
}
document.addEventListener('change',async e=>{
 if(e.target.id!=='modelFile12'||!e.target.files?.length)return
 const data=new FormData();data.append('file',e.target.files[0])
 $('packState12').textContent='正在读取离线包并校验文件…'
 try{
  await api.json('packs',data);await showPacks()
 }catch(e){api.notify(e.message);if($('packState12'))$('packState12').textContent=e.message}
})


const predictMap={askText:'ask',intent:'canvas',query:'search',noteAsk12:'note',libraryAsk12:'library'}
let seq12=0,waiting12=0,offer=null
function dismiss12(){
 clearTimeout(waiting12);++seq12
 offer?.bar.remove();offer=null
}
function accept12(i=0){
 if(!offer)return
 const {field,items}=offer
 const txt=items[i]
 dismiss12()
 if(!txt||!field.isConnected)return
 field.value=txt;field.focus();field.setSelectionRange(txt.length,txt.length)
 field.dispatchEvent(new Event('input',{bubbles:true}))
 dismiss12()
}
function predict12(field){
 dismiss12()
 const mode=predictMap[field.id]||(field.name==='template'?'template':null)
 if(!mode||!api?.read()?.state?.settings?.predict)return
 const ticket=seq12,value=field.value
 waiting12=setTimeout(async()=>{
  try{
   const {items}=await api.json('predict',{mode,prefix:value,mid:mode==='canvas'?$('canvasMid')?.value:api.read().mid})
   if(ticket!==seq12||!items.length||document.activeElement!==field||field.value!==value)return
   const bar=document.createElement('div')
   bar.className='predict12';bar.setAttribute('role','group');bar.setAttribute('aria-label','本地输入预测')
   bar.innerHTML='<small>Tab 采纳 · Esc 忽略</small>'+items.map((x,i)=>'<button type="button" data-pred="'+i+'" title="'+esc(x)+'">'+esc(x)+'</button>').join('')
   bar.addEventListener('pointerdown',e=>e.preventDefault())
   bar.addEventListener('click',e=>{const p=e.target.closest('[data-pred]');if(p)accept12(+p.dataset.pred)})
   offer={bar,field,items}
   const anchor=field.closest('.row')||field
   anchor.insertAdjacentElement('afterend',bar)
  }catch{}
 },value?155:40)
}
let pointer12=false
document.addEventListener('pointerdown',e=>{pointer12=true},true)
document.addEventListener('pointerup',()=>{pointer12=false;setTimeout(()=>{if(offer&&document.activeElement!==offer.field)dismiss12()},0)},true)
document.addEventListener('pointercancel',()=>{pointer12=false;dismiss12()})
document.addEventListener('focusin',e=>{if(!pointer12||predictMap[e.target.id]||e.target.name==='template')predict12(e.target)})
document.addEventListener('focusout',()=>{if(!pointer12)dismiss12();else{clearTimeout(waiting12);++seq12}})
document.addEventListener('input',e=>{if(!e.isComposing)predict12(e.target)})
document.addEventListener('compositionstart',dismiss12)
document.addEventListener('compositionend',e=>predict12(e.target))
document.addEventListener('keydown',e=>{
 if(e.isComposing&&e.key==='Enter'){e.stopImmediatePropagation();return}
 if(!offer||e.target!==offer.field||e.isComposing)return
 if(e.key==='Escape'||(e.key==='Tab'&&!e.shiftKey)){
  e.stopImmediatePropagation();e.preventDefault()
  if(e.key==='Tab')accept12();else dismiss12()
 }
},true)
function libraryRows(docs){
 return docs.map(d=>'<article class="kb12"><small>'+esc(d.kind)+' · K'+d.id+'</small><h3>'+esc(d.title)+'</h3><p>'+esc(d.excerpt)+'</p><div class="row">'+b('打开笔记','openNote',d.id,'soft')+(d.mid?b('回到会议','meeting',d.mid,'link'):'')+b('移出知识库','forget12',d.id,'link')+'</div></article>').join('')
}
async function kb12(){
 const x=await api.json('knowledge')
 api.popup('会议知识库','<p>自动归档的纪要和你主动加入的笔记。移出后保留原笔记。</p><div class="row"><input id="libraryAsk12" class="grow" placeholder="搜索已有资料或输入问题">'+b('查找依据','find12','','primary')+'</div><div id="libReply12"></div><div id="libList12">'+(libraryRows(x.items)||'<p>暂无资料。可以先打开一篇笔记，点击加入知识库。</p>')+'</div>'+b('前往笔记','notes'))
}
function contextView(x){
 return '<h3>'+esc(x.title)+'</h3><h3>本次需要跟进</h3>'+(x.tasks.map(t=>'<p>'+esc([t.owner,t.text,t.due].filter(Boolean).join(' · '))+b('查原文','hit',t.m+':'+t.id,'link')+'</p>').join('')||'<small>未找到同主题的待处理事项。</small>')+
 '<h3>相关知识</h3>'+(libraryRows(x.docs)||'<small>暂无匹配的知识条目。</small>')+
 (x.events?.length?'<h3>Agent 记录</h3>'+x.events.map(e=>'<p>'+esc(e.created.slice(11)+' · '+e.step+' · '+e.detail)+'</p>').join(''):'')
}
async function brief12(mid=''){
 const x=await api.json('context',{mid})
 api.popup(mid?'会议依据与进度':'会前简报',contextView(x)+b('知识库','knowledge12','','soft')+b('打开日程','calendar'))
}
async function insights12(mid){
 const holder=$('insights12')
 if(!holder)return
 const x=await api.json('context',{mid})
 if(holder!==$('insights12'))return
 let a=x.audit
 holder.innerHTML=(a?'<small>'+esc(a.mode)+' · '+a.headings.length+' 个章节 · '+a.quoted.length+' 条原文 · '+a.unresolved+' 项待补充</small>':'<small>本场发言为主，历史资料仅作参考。</small>')+
 b('历史 '+x.docs.length+' · 跟进 '+x.tasks.length,'context12',mid,'soft')+
 (a?'<div class="row">'+a.quoted.slice(0,10).map(i=>b('['+i+']','locate',i,'link')).join('')+'</div>':'')
}

export function replyCard(r,mid,log=false){
 const direct=r.note?b('打开依据','openNote',r.note,'soft'):r.ref?b('定位依据','hit',r.origin+':'+r.ref,'soft'):''
 const other=r.other?b(r.mode==='冲突'?'对照另一条':'初始任务','hit',r.second_mid+':'+r.other,'soft'):''
 const tag=r.mode||r.phase
 return '<article class="suggestion12 answer15" data-mode="'+esc(tag)+'"><div class="row between"><span class="tag">'+esc(tag)+'</span><small>'+esc([log?r.title:'',r.speaker].filter(Boolean).join(' · '))+'</small></div>'+
 '<strong>'+esc(r.text)+'</strong><p>'+esc(r.answer)+'</p>'+
 (r.mode==='冲突'&&r.second_text?'<div class="compare15"><blockquote><small>'+esc(r.source)+'</small>'+esc(r.first_text||'请打开依据核对')+direct+'</blockquote><blockquote><small>'+esc(r.second_title)+'</small>'+esc(r.second_text.slice(0,160))+other+'</blockquote></div>':'')+
 '<small>'+esc([r.mode==='冲突'?'':r.source,r.reason].filter(Boolean).join(' · '))+'</small>'+
 '<div class="row">'+(r.task?b('任务轨迹','trail14',r.task,'primary'):'')+(r.mode==='冲突'&&r.second_text?'':direct+other)+b('查看提问','hit',mid+':'+r.line,'link')+
 (!log?b('回复设置','coLive',mid,'link'):'')+
 (r.phase==='草稿'&&r.mode==='原话'&&r.answer.length<=36?b('用作回复草稿','draftOwn',mid+':'+r.line,'soft'):'')+'</div></article>'
}
async function assistantUI(id='',draft=''){
 const d=await api.json('assistant?mid='+encodeURIComponent(id))
 api.resetAudio()
 if($('preview'))URL.revokeObjectURL($('preview').src)
 const mid=id||d.mid,can=!!mid&&mid===d.mid&&d.routes.length&&d.ready
 const log=d.recent.map(r=>replyCard(r,r.m,true)).join('')
 const selected=d.recent.find(r=>String(r.line)===draft&&r.phase==='草稿'&&r.mode==='原话')
 if(draft&&!selected)throw new Error('建议已撤回，请重新核对原话')
 api.popup('会中助手', '<div class="row between"><strong>点名提问 · '+(d.grant?'已授权一次':'仅生成建议')+'</strong>'+b('刷新','coLive',mid,'link')+'</div>'+
 (d.grant?'<article><p>'+esc((d.grant.asker?d.grant.asker+' 提问 · ':'')+d.grant.cue)+' → '+esc(d.grant.answer)+'</p>'+b('立即撤销本场代答','cancelOwn',mid,'primary')+'</article>':'')+
 '<div id="ownStatus" role="status"></div>'+
 (draft?'<article><strong>'+esc(selected.text)+'</strong><p>'+esc(selected.answer)+'</p><small>按原话核对。草稿不会直接发声，授权只对之后再次出现的完整提问生效。</small></article>':
    (log?'<details open><summary>最近提问 · '+d.recent.length+'</summary>'+log+'</details>':'<p class="muted">系统音轨和手动添加的提问都会生成建议。手动记录不会触发代答。</p>'))+
 '<h3>'+(d.cloudTTS?'云端合成 · 服务商音色':'本人声音')+'</h3>'+(d.ready?'':'<p>请在设置的离线组件中导入 EchoDesk-voice.echomodel。自动代答还需 SenseVoice 回听校验。</p>')+
 (d.created||d.cloudTTS?(d.cloudTTS?'<small>回复文字发往合成服务，不发送本人声纹。缺少本地回听模型时，将用已启用的云转写校验合成音频。</small>':'<div class="row between"><small>本机已加密保存 · '+esc(d.created)+'</small>'+b('删除样本并撤销','dismissOwn',mid,'link')+'</div>')+
 '<label>回复原话，自动加上“这是智能助手”<input id="ownA" maxlength="36" placeholder="会议决定周五发布新版本。"></label>'+b('合成试听','sampleOwn',mid,'soft')+
 '<h3>本场自动回复</h3><label>别人叫我的称呼<input id="myAlias" placeholder="小林"></label><label>紧接称呼的完整问题<input id="ownQ" placeholder="新版本什么时候发布"></label>'+
 '<label>限定提问人（选填）<select id="ownAsker"><option value="">不限制提问人，仅匹配完整称呼和问题</option>'+d.askers.map(name=>opt(name,name)).join('')+'</select></label>'+
 '<small>选择已登记成员后，仅在该声纹匹配、语音时长和相似度足够时尝试代答。声纹可能误判。</small>'+
 '<label>仅输出到专用虚拟线路<select id="ownRoute"><option value="">选择已接入会议麦克风的线路</option>'+d.routes.map(r=>opt(r.id,r.name)).join('')+'</select></label>'+
 '<small>本场 10 分钟内限一次。匹配完整问题后等待 3 秒，可取消。敏感提问、插话或断线时停止。助手不会打开麦克风。</small>'+
 (can?'<label class="row"><input type="checkbox" id="ownAuto">已试听该条回复并告知参会者，授权使用此音频</label>'+b('回听校验并授权一次','armOwn',mid,'primary'):'<p class="warn">需在当前会议采集系统音轨，配置合成服务并连接虚拟音频线路。</p><input hidden id="ownAuto">'):
 '<p>安静环境下，按自然语速朗读 3–15 秒</p><blockquote>'+esc(d.script)+'</blockquote>'+b('开始录制','record','','soft')+' <small id="recordState"></small><label class="row"><input type="checkbox" id="ownConsent">这是我本人声音，授权在本机加密保存并合成。可随时撤销。</label>'+b('保存本人样本','enrollOwn',mid,'primary'))+
 '<audio controls hidden id="preview"></audio>')
 if(selected&&$('ownA')){
    $('ownA').value=selected.answer
    const match=selected.text.match(/^([\u4e00-\u9fffA-Za-z]{2,12})[，,]\s*(.+)$/)
    $('myAlias').value=match?.[1]||''
    $('ownQ').value=(match?.[2]||selected.text).replace(/[？?。]+$/,'')
    if(d.askers.includes(selected.speaker))$('ownAsker').value=selected.speaker
 }
}
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('cancelBanner'))api.json('assistant',{op:'cancel'}).catch(()=>{})})

let activeDoc
function documentView(doc,imported=false){
 const {cached=0,uncomputed=0}=doc.stats||{}
 const warning=[cached&&cached+' 个公式使用上次保存的结果，可能过期',uncomputed&&uncomputed+' 个公式没有缓存，已保留为文本'].filter(Boolean).join('，')
 activeDoc={title:doc.title,body:doc.body}
 api.popup('文档预览','<div class="row docHead16"><strong class="fill11">'+esc(doc.title||'无标题笔记')+'</strong>'+(imported?b('保存为私人笔记','copyOffice','','primary'):'')+'</div>'+
  (warning?'<p class="formula16">'+warning+'。请在原表核对，导出时不会执行公式。</p>':'')+
  '<div class="docNav16"><select id="docOutline" aria-label="跳转到章节" hidden></select><input id="docFind" type="search" placeholder="查找姓名、任务或关键词" aria-label="查找文档内容" maxlength="128"><small id="docHits" aria-live="polite"></small><button id="docPrev" type="button" aria-label="上一处" disabled>↑</button><button id="docNext" type="button" aria-label="下一处" disabled>↓</button></div>'+
  '<article id="officePreview" tabindex="0" aria-label="文档正文"></article><div class="row docSave16"><small>导出全文</small>'+['docx','xlsx','pptx','md'].map(fmt=>b(fmt.toUpperCase(),'exportOffice',fmt,'soft')).join('')+'</div>')
 const preview=$('officePreview'),outline=$('docOutline'),find=$('docFind'),hits=$('docHits'),prev=$('docPrev'),next=$('docNext')
 const observer=new MutationObserver(()=>{
  if(!preview.querySelector('.mdEcho'))return
  observer.disconnect()
  const headings=[...preview.querySelectorAll('h1,h2,h3,h4,h5,h6')]
  const cells=[...preview.querySelectorAll('th,td,p,h1,h2,h3,h4,h5,h6,pre,li')].filter(el=>!el.querySelector('p,li'))
  const index=cells.map(el=>el.textContent.toLowerCase())
  let selected,found=[],position=0
  const reveal=el=>{
   selected?.classList.remove('docHit16');selected=el
   if(!el)return
   el.classList.add('docHit16')
   el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})
  }
  if(headings.length){
   outline.hidden=false;outline.add(new Option('目录 · '+headings.length+' 节',''))
   headings.forEach((h,i)=>outline.add(new Option(h.textContent,String(i))))
   outline.onchange=()=>{
    find.value='';search()
    if(outline.value==='')preview.scrollTop=0
    else reveal(headings[Number(outline.value)])
   }
  }
  const step=by=>{
   if(!found.length)return
   position=(position+by+found.length)%found.length
   reveal(found[position]);hits.textContent=(position+1)+' / '+found.length
  }
  const search=()=>{
   const query=find.value.trim().toLowerCase()
   found=query?cells.filter((_,i)=>index[i].includes(query)):[]
   position=0;prev.disabled=next.disabled=found.length<2
   if(found.length)step(0)
   else{reveal(null);hits.textContent=query?'未找到':''}
  }
  find.oninput=()=>{outline.value='';search()}
  find.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();step(e.shiftKey?-1:1)}}
  prev.onclick=()=>step(-1);next.onclick=()=>step(1)
 })
 observer.observe(preview,{childList:true,subtree:true})
 viewMD('officePreview',doc.body)
}
let revision12
async function reviewUI(mid){
 const data=await api.json('review/'+mid)
 revision12=data
 const r=data.revision,original=JSON.parse(r?.original||'[]'),newer=JSON.parse(r?.proposal||'[]')
 const track=t=>t.startsWith('person')?'人声轨 '+t.slice(6):({mic:'麦克风',system:'系统回放',file:'文件'}[t]||'手记')
 const time=v=>Math.floor(v.start/960000)+':'+String(Math.floor(v.start/16000)%60).padStart(2,'0')
 const label=v=>track(v.track)+' · '+time(v)+' · '+(v.speaker||'未识别')
 const source=newer.length?newer:data.lines
 const names=[...new Set(source.map(v=>v.speaker).filter(Boolean))]
 const busy=r?.phase==='处理中'
 api.popup('全轨复核与认人','<div class="row between"><span class="tag">'+esc((r?.source||'本机')+' · '+(r?.phase||'尚未复核'))+'</span>'+b('刷新','review12',mid,'link')+'</div><p>'+esc(r?.detail||'会后按原始音轨做非流式转写，并在本机核对发言人。')+'</p>'+
 (busy?'<progress max="100" value="'+r.progress+'"></progress>':'<div class="row">'+b(data.cloud?'云端非流式复核 · 上传录音':'本机重新复核','rerun12',mid,'soft')+(r?.phase==='待核对'&&newer.length?b('核对后采用候选稿','adopt12',mid,'primary'):'')+'</div>')+
 '<div class="row">'+names.slice(0,18).map(n=>'<small class="tag">'+esc(n)+' · '+source.filter(v=>v.speaker===n).length+' 段</small>').join('')+'</div>'+
 (!busy&&data.tracks.length?b('按说话人提取声纹','groupVoice','','soft'):'')+
 (!busy&&data.lines.length?'<details><summary>纠正姓名 · 只影响本场，不登记声纹</summary><select id="sentence12" aria-label="选择原话">'+data.lines.map(v=>opt(v.id,label(v)+'　'+v.text.slice(0,45))).join('')+'</select><div class="row"><input class="fill11" id="person12" placeholder="姓名">'+b('确认标注','fix12',mid,'soft')+'</div><label class="row"><input id="group12" type="checkbox">同时修改同一音轨中相同匿名编号的发言</label></details>':'')+
 (!busy?'<details><summary>导入阿里云非实时识别结果</summary><p>选择对应的单声音轨和百炼返回的 JSON 文件。编号仅用于本次分组，姓名来自本机已授权声纹。请先对齐起始时间。</p><select id="aliTrack" aria-label="源音轨">'+data.tracks.map(t=>opt(t,track(t))).join('')+'</select><input type="file" accept=".json" id="aliResult"><small>读取 transcripts → sentences 的毫秒时间戳及 speaker_id。支持逐轨导入。</small></details>':'')+
 (!busy&&data.lines.length?'<div class="row">'+(data.readingPhase==='整理中'?'<span>正在校对中文可读稿…</span>':b(data.readable.length?'重新生成可读稿':'生成中文可读稿','reading23',mid,'soft'))+'<small>'+esc(data.readingPhase||'使用当前文本模型，可能产生费用。逐字稿不变。')+'</small></div>':'')+
 '<div id="readModes" class="row"></div><div id="readLines"></div>')
 const file=$('aliResult')
 if(file)file.onchange=async()=>{
  try{
   if(!file.files.length)return
   if(file.files[0].size>24*1024*1024)throw Error('请选择小于 24 MB 的单轨识别结果')
   const result=JSON.parse(await file.files[0].text())
   if(result.transcripts?.length!==1||!result.transcripts[0]?.sentences?.length)throw Error('请选择含逐句时间戳的单声道识别结果')
   await api.json('review/'+mid,{op:'start',track:$('aliTrack').value,result});await api.refresh();await reviewUI(mid)
  }catch(e){api.notify(e.message)}
 }
 const modes=$('readModes'),box=$('readLines')
 const edits=new Map((data.readable||[]).map(x=>[x.id,x]))
 const reading=data.lines.filter(x=>edits.has(x.id)).map(x=>({...x,text:edits.get(x.id).text,evidence:edits.get(x.id).method}))
 for(const [name,values] of [['中文可读稿',reading],['当前逐字稿',data.lines],['复核结果',newer],['最初原稿',original]]){
  if(!values.length)continue
  const choice=document.createElement('button')
  choice.textContent=name+' · '+values.length
  modes.append(choice)
  choice.onclick=()=>{
   for(const btn of modes.children)btn.classList.toggle('soft',btn===choice)
   box.innerHTML=''
   let index=0
   function more(){
    const part=values.slice(index,index+40);index+=part.length
    box.insertAdjacentHTML('beforeend',part.map(v=>'<article><div class="row between"><strong>'+esc(label(v))+'</strong><small>'+esc((v.cluster?'云端编号 '+v.cluster+' · ':'')+(v.evidence||'')+(v.score!=null?'　相似度 '+Number(v.score).toFixed(3):''))+'</small></div><p>'+esc(v.text)+'</p></article>').join(''))
    if(index<values.length){const next=document.createElement('button');next.textContent='继续查看';next.onclick=()=>{next.remove();more()};box.append(next)}
   }
   more()
  }
  if((!reading.length&&name==='复核结果')||modes.children.length===1)choice.click()
 }
 if(busy||data.readingPhase==='整理中')setTimeout(()=>{if(modes===$('readModes')&&$('dialog').open)reviewUI(mid).catch(e=>api.notify(e.message))},1800)
}
