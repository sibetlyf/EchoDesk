let api,trail=[],last='',returning=false,seen='',watchKey='',cache=null,clip='',requestId=0
const $=id=>document.getElementById(id)
const esc=x=>api.escapeText(x),b=(...x)=>api.button(...x)
const names={hub:'首页',library:'会议库',calendar:'日程',notes:'私人笔记',board:'工作台',voice:'语音与声纹',settings:'设置',meeting:'会议',search:'跨会检索'}
const stateMap={live:'会中信号',running:'运行中',absent:'未运行',possible:'疑似通话',reconnect:'正在重连',ended:'会议结束',waiting:'等候准入'}
const opt=(v,t,current)=>'<option value="'+esc(v)+'" '+(current===v?'selected':'')+'>'+esc(t)+'</option>'
function appearance(){
 document.body.classList.toggle('day',localStorage.echoDay==='1')
 document.body.classList.toggle('rail',localStorage.echoRail==='1')
 document.documentElement.style.setProperty('--size',(Number(localStorage.echoSize)||14)+'px')
}
export function extension(ctx){
 api=ctx;appearance()
 document.addEventListener('keydown',e=>{
 if(e.key.toLowerCase()==='k'&&e.ctrlKey&&!$('dialog').open){e.preventDefault();api.go('search')}
 })
 document.addEventListener('input',e=>{
 if(e.target.id==='processFind'){
  const s=e.target.value.toLowerCase()
  for(let item of document.querySelectorAll('#processList .rule'))item.hidden=!item.textContent.toLowerCase().includes(s)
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
 $('toolbar').innerHTML=(page!=='hub'?b('←','back11','','link')+b('首页','hub','','link')+' / ':'')+'<strong>'+esc(m?.title||names[page])+'</strong><span class="fill11"></span>'+b('搜索会议　Ctrl K','search')+b('智能画布','canvas',m?.id||'','soft')+b('Aa '+(localStorage.echoSize||14),'appearance')+b(document.body.classList.contains('day')?'夜间':'日间','day11')
}
export function afterPage(page,m,s,markdown){
 if(page==='meeting'&&m){
 insights12(m.id).catch(()=>{})
 const report=s.reports.find(x=>x.mid===m.id),summary=document.querySelector('.summary')
 if(report&&summary){summary.id='summary11';markdown('summary11',report.body)}
 }
 if(page==='settings')showPacks()
 if(page==='voice'){
 const title=$('legacy').querySelector('header')
 if(title)title.insertAdjacentHTML('afterend','<div class="tips11">录制参考台词　“大家好，我们先核对本周交付进度。第二批二十四台设备，周三下午三点送达。如果计划有变化，请提前告诉我。”</div>')
 }
}
let busy=false
export async function pulse(){
 if(!api||busy)return
 const {page,mid,state}=api.read()
 if(page!=='meeting'||!state?.recording)return
 busy=true
 try{
 const d=await api.json('pulse')
 if(api.read().mid!==mid||d.mid!==mid||!$('pulse11'))return
 $('pulse11').textContent=d.waiting?'通话暂时中断，正在等待原会议恢复…':Object.values(d.recovering).join(' ')||(d.lag>1?'后台还有 '+d.lag+' 段音频正在识别':'')
 }catch{}finally{busy=false}
}
async function detect(){
 let x=cache=await api.json('watch')
 api.popup('检测会议','<div class="row between"><p>默认先提醒，授权后才会录音。</p>'+b('从正在运行的软件添加','chooseApp','','primary')+b('刷新','detect')+'</div><div class="rulebox">'+x.apps.map(r=>'<div class="rule"><div class="fill11"><b>'+esc(r.name)+'</b><small>'+esc(r.custom?(r.signal==='live'?'进程正在运行':'进程未运行'):stateMap[r.signal])+' · '+({ask:'询问',off:'已关闭',auto:'已授权自动录音'}[r.mode])+'</small></div>'+
 (r.mid?b('返回会议','meeting',r.mid):r.signal==='live'||r.signal==='possible'?b('开始记录','monitorRoom',r.key,'soft'):'')+b('触发规则','rule',r.key)+(r.custom?b('移除','delRule',r.key):'')+'</div>').join('')+'</div><div class="row"><label class="fill11">重连等待时间（秒）<input type="number" min="15" max="900" id="grace" value="'+x.grace+'"></label>'+b('保存等待时间','saveGrace')+'</div><small>暂时失联会暂停自动采集，重新连接后续写同一份转写。收到明确结束信号或超过等待时间后整理。手动暂停会保留。</small><p class="warn">'+esc(x.problem)+'</p><details><summary>最近触发记录</summary>'+x.events.map(v=>'<p>'+esc(v.at+' · '+v.detail)+'</p>').join('')+'</details>')
}
let apps=[]
async function pick(){
 apps=await api.json('running')
 api.popup('选择正在运行的软件','<p>按程序路径识别。选中后可选择提醒或自动记录，程序退出将触发重连等待。</p><input id="processFind" placeholder="输入程序名，如 Zoom、Wemeet…" aria-label="搜索运行中的软件"><div id="processList">'+apps.map(a=>'<div class="rule"><div class="fill11"><strong>'+esc(a.name)+'</strong> <small>'+esc(a.path)+'</small></div>'+b('添加','rule',a.key,'soft')+'</div>').join('')+'</div>'+b('返回','detect'))
 $('processFind').focus()
}
async function rule(id){
 const r=cache?.apps.find(a=>a.key===id)||apps.find(a=>a.key===id)
 if(!r)throw Error('请重新选择应用')
 const devices=await api.json('devices').catch(()=>[])
 const custom=id.startsWith('exe-')
 api.popup('触发规则 · '+esc(r.name),'<form id="rule11"><p>'+(custom?'只要该程序运行即触发，包括程序在后台空闲的时间。浏览器、聊天软件建议选择提醒。':'只有连续检测到会中窗口或通话控件才触发。仅打开客户端不会自动录制。')+'</p><label>触发后<select name="mode" id="ruleMode">'+[['ask','提醒我确认'],['auto','自动开始录音和转写'],['off','关闭此规则']].map(([v,t])=>opt(v,t,r.mode||'ask')).join('')+'</select></label><div id="autoTracks" '+(r.mode==='auto'?'':'hidden')+'>'+api.devicesView(devices)+'<p>系统回放包含整台设备的声音，可能包含其他应用的内容。授权会持续生效，直到关闭规则。设备变更时需要重新选择。</p><label class="row"><input type="checkbox" name="consent">我已获准为该应用的会议自动录音</label></div></form>'+(r.mid?'<p class="warn">修改规则将结束当前自动记录。</p>':'')+b('返回检测','detect')+b('保存触发规则','saveRule',id,'primary'))
 for(let [track,info] of Object.entries(r.tracks||{})){
  const dev=devices.find(d=>d.name===info.name&&d.loop===(track==='system'))
  if(dev)$('rule11').elements[track].value=dev.id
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
 api.popup('智能画布','<div class="row"><select aria-label="选择会议" id="canvasMid">'+state.meetings.map(m=>opt(m.id,m.title,meet.id)).join('')+'</select><select aria-label="提示位置" id="bubblePlace">'+[['near','结果上方'],['top','画布顶部'],['side','材料栏内']].map(([v,t])=>opt(v,t,localStorage.bubblePlace||'near')).join('')+'</select></div><div id="hintTop"></div><div class="row"><input id="intent" class="fill11" placeholder="按负责人或议题整理原话">'+b('生成画布','makeCanvas','','primary')+'</div><div class="row">'+['按发言人','只看风险','只看待办'].map(t=>b(t,'makeCanvas',t,'link')).join('')+'</div><div id="hintNear"><p id="canvasHint" role="status"></p></div><div id="composition"></div><div id="hintSide"></div>')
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
async function make(goal){
 const run=++requestId
 const mid=$('canvasMid').value
 if(goal)$('intent').value=goal
 $('composition').innerHTML=''
 tip('正在整理会议证据…')
 try{
 const d=await api.json('canvas',{mid,q:$('intent').value})
 if(run!==requestId||!$('composition'))return
 const [a,c,v]=d.packets
 if(a.createSurface.surfaceId!==d.surface)throw Error('画布已过期')
 let nodes=new Map(c.updateComponents.components.map(n=>[n.id,n])),facts=v.updateDataModel.value.facts
 canvasData={...d,mid}
 function draw(id){
  const n=nodes.get(id)
  if(n.component==='Card'){
   let f=facts[n.binding['@path'].split('/').at(-1)]
   return '<article><small>'+esc(f.speaker||'发言人')+' · '+Math.floor(f.start/16000)+' 秒</small><p>'+esc(f.text)+'</p><div class="row">'+b('原文','hit',mid+':'+f.id,'link')+Array.from(new Set([n.intent,'task','star','note'])).map(x=>b({task:'转待办',note:'记笔记',star:'收藏'}[x],'applyCanvas',x+':'+f.id,x===n.intent?'soft':'link')).join('')+'</div></article>'
  }
  let content=n.children.map(draw).join('')
  return n.component==='Fold'?'<details><summary>'+esc(n.label)+'</summary>'+content+'</details>':(n.label?'<h3>'+esc(n.label)+'</h3>':'')+'<div class="'+(n.component==='Grid'?'canvasGrid':'')+'">'+content+'</div>'
 }
 $('composition').innerHTML=draw('root')
 tip(d.source+' · '+new Set(c.updateComponents.components.filter(n=>n.component==='Card').map(n=>n.id)).size+' / '+d.count+' 条入图。最多分析前 40 条匹配原话。')
 }catch(e){if(run===requestId)tip(e.message)}
}
export async function extras(a,id,el){
 const {state,mid,page}=api.read(),json=api.json
 switch(a){
 case 'choose12':$('modelFile12').click();break
 case 'reload12':await showPacks();break
 case 'download12':await json('packs',{key:id});await showPacks();break
 case 'useQwen':$('provider').value='bundled';$('provider').dispatchEvent(new Event('change',{bubbles:true}));api.notify('已选择本地 Qwen，请保存设置');break
 case 'moreASR':$('catalog').scrollIntoView({behavior:'smooth'});break
 case 'pullQwen':{
  const el=$('llm-store').querySelector('details');el.open=true
  el.scrollIntoView({behavior:'smooth'});api.notify('在下方模型库确认下载 Qwen 1.5B');break}
 case 'back11':{
  const [k,v]=(trail.pop()||'hub|').split('|');returning=true;await api.go(k,v);break}
 case 'rail':localStorage.echoRail=document.body.classList.contains('rail')?'0':'1';appearance();break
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
 case 'monitorRoom':{
  const x=await json('watch'),r=x.apps.find(e=>e.key===id)
  if(!r)throw Error('检测信息已变化')
  const data=await json('join',{title:r.name+' '+new Date().toLocaleTimeString(),url:''})
  await api.go('meeting',data.id);watchKey={id,mid:data.id}
  document.querySelector('[data-action="recordRoom"]')?.click();break}
 case 'beginRoom':if(watchKey?.mid===api.read().mid&&$('capture')&&!$('capture').elements.watch){let h=document.createElement('input');h.type='hidden';h.value=watchKey.id;h.name='watch';$('capture').append(h)}return false
 case 'quickSave':{
  const txt=$('quickNote').value.trim();if(!txt)throw Error('请输入笔记')
  await json('notes',{title:txt.slice(0,24),body:txt});localStorage.removeItem('echo.pad');await api.go('notes');break}
 case 'canvas':await canvas(id);break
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
 case 'agentCenter':{
  const log=await json('activity')
  api.popup('会议 Agent','<p>会后整理、提取待办、关联历史、归档至笔记</p>'+b('配置模型和自动化','settings')+'<h3>最近运行</h3>'+state.reports.slice(0,10).map(r=>'<p>'+b(state.meetings.find(m=>m.id===r.mid)?.title||'会议','meeting',r.mid,'link')+' · '+esc(r.phase)+'</p>').join('')+log.map(r=>'<p>'+esc(r.title+' · '+r.kind+' · '+r.summary)+'</p>').join(''));break}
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
  box.innerHTML='<h2>离线组件</h2><p>按需安装。文字记录与云端纪要可直接使用。语音转写需要本机语音包。</p>'+
  x.items.map(m=>'<div class="rule"><div class="fill11">'+esc(m.name)+'<small>'+Math.round(m.size/1048576)+' MB · '+(m.ready?'可用':'未安装')+'</small></div>'+
  (m.ready?(m.id==='qwen'?b('选用','useQwen','','soft'):''):m.id==='qwen'?b('下载','pullQwen'):m.id==='whisper'?b('模型库','moreASR'):x.busy?'':b('下载','download12',m.id,'soft'))+'</div>').join('')+
  '<div class="row"><input id="modelFile12" type="file" accept=".echomodel" hidden>'+b('导入离线包','choose12')+b('刷新状态','reload12')+'</div><small id="packState12">'+esc(x.status||'文件仅在本机校验，安装完成后可选择模型。')+'</small>'+(x.busy?'<progress max="100" value="'+x.progress+'"></progress>':'')
  if(x.busy)packsTimer=setTimeout(showPacks,1500)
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

