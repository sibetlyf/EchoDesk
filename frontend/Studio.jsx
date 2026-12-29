// Ported from EchoDesk Design 30 Studio. Only persisted source IDs cross the desktop bridge.
import React,{useState as state,useRef as ref,useEffect} from 'react'
const uid=()=>crypto.randomUUID()
function download(name,body){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([body],{type:'application/octet-stream'}))
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
function B({doit,c,children}){return <button type="button" aria-pressed={c==='on'} onClick={doit}>{children}</button>}
function wire25(x,y){
 let dx=y.x-x.x,dy=y.y-x.y
 if(Math.abs(dx)<215){let a=x.y+(dy>=0?94:0),b=y.y+(dy>=0?0:94),c=(a+b)/2
 return 'M'+(x.x+105)+' '+a+' C'+(x.x+105)+' '+c+' '+(y.x+105)+' '+c+' '+(y.x+105)+' '+b}
 let a=x.x+(dx>=0?210:0),b=y.x+(dx>=0?0:210),c=(a+b)/2
 return 'M'+a+' '+(x.y+47)+' C'+c+' '+(x.y+47)+' '+c+' '+(y.y+47)+' '+b+' '+(y.y+47)
}
function export25(svg){
 let {x,y,width,height}=svg.firstElementChild.getBBox(),copy=svg.cloneNode(true)
 copy.firstElementChild.removeAttribute('transform')
 copy.setAttribute('viewBox',[x-20,y-20,width+40,height+40].join(' '))
 copy.setAttribute('width',width+40);copy.setAttribute('height',height+40)
 download('画布.svg',new XMLSerializer().serializeToString(copy))
}
export function Studio({doc,call,info:notify,run,sources,open,append}){
 const id=String(doc.id),n=doc
 const any=k=>sources.find(v=>String(v.id)===String(k))
 const make=(t,x,y,src,kind='卡片')=>({id:uid(),t,x,y,src,kind,color:'#8755d9'})
 const [version,V]=state(null),[scene,S]=state({a:[],ink:[],edges:[]}),[dirty,mark]=state(false)
 useEffect(()=>{let alive=true;call('studio',{id:doc.id}).then(v=>{
 if(!alive)return
 const root=make(doc.title,50,60,id)
 S(v.value||{a:[root],edges:[],ink:[]});V(v.version)
 }).catch(e=>notify(e.message));return()=>{alive=false}},[doc.id])
 async function save(){const r=await call('studio',{id:doc.id,value:scene,version});V(r.version);mark(false);notify('已保存高级画布')}
 function task(text){run(async()=>{await call('capture',{kind:'待办',body:'- [ ] '+text,tag:'画布',source:doc.title});notify('已加入笔记收件箱 · 待办')})}
 let [sel,L]=state([]),[zoom,Z]=state(1),[pan,P]=state([0,0]),[pen,F]=state('选择'),[source,H]=state(id),past=ref([]),future=ref([]),drag=ref(),svg=ref()
 let {a,edges,ink}=scene,one=a.find(v=>v.id===sel[0]),find=k=>a.find(v=>v.id===k)
 function commit(s,old=scene){past.current=[...past.current.slice(-39),old];future.current=[];put(s)}
 function put(s){S(s);mark(true)}
 function undo(from,to){if(!from.current.length)return notify(from===past?'还没有可撤销的操作':'还没有可重做的操作');if(from.current.length){to.current.push(scene);put(from.current.pop());L([])}}
 function change(p){commit({...scene,a:a.map(x=>sel.includes(x.id)?{...x,...p}:x)})}
 function tree(){
 let pool=n.body?.split('\n').filter(x=>x.startsWith('#')).map(x=>x.replace(/^#+ /,''))||[]
 if(!pool.length)pool=(n.body||'').split('\n').filter(x=>x.trim()).slice(0,24);if(!pool.length)return notify('请先填写笔记')
 let root=make(n.title,50,90,id),rows=pool.map((t,i)=>make(t,350,40+i*122,id))
 commit({a:[root,...rows],edges:rows.map(v=>[root.id,v.id]),ink:[]});L([]);P([0,0]);Z(1)
 }
 async function loadScene(f){if(!f)return
 try{if(f.size>2000000)throw Error();let s=JSON.parse(await f.text()),a=s.a
 if(!Array.isArray(a)||a.length>600||a.some(v=>typeof v.t!=='string'||typeof v.id!=='string'||typeof v.kind!=='string'||!/^#[0-9a-f]{6}$/i.test(v.color)||![v.x,v.y].every(Number.isFinite)||v.src&&!any(v.src))||new Set(a.map(v=>v.id)).size!==a.length||!Array.isArray(s.edges)||s.edges.some(e=>!Array.isArray(e)||e.length!==2||e.some(k=>!a.some(v=>v.id===k)))||!Array.isArray(s.ink)||s.ink.some(line=>!Array.isArray(line.pts)||line.pts.some(pair=>!Array.isArray(pair)||pair.length!==2||!pair.every(Number.isFinite))))throw Error()
 commit(s);L([]);P([0,0]);Z(1)}catch{notify('画布格式无效或缺少引用来源')}}
 function add(kind,src){let x=make(any(src)?.title||kind,(130-pan[0])/zoom+15*(a.length%8),(85-pan[1])/zoom+20*(a.length%6),src,kind);commit({...scene,a:[...a,x]});L([x.id]);F('选择')}
 function xy(e){let b=svg.current.getBoundingClientRect();return [(e.clientX-b.left-pan[0])/zoom,(e.clientY-b.top-pan[1])/zoom]}
 let [rect,Q]=state(null)
 function group(k){let v=find(k);return v?.group?a.filter(x=>x.group===v.group).map(x=>x.id):[k]}
 function spread(){
 let list=a.filter(v=>sel.includes(v.id)&&!v.lock).sort((a,b)=>a.x-b.x),x=list[0]?.x
 if(list.length<2)return notify('请选择至少两个未锁定节点')
 let step=Math.max(234,(list.at(-1).x-x)/(list.length-1))
 commit({...scene,a:a.map(v=>list.includes(v)?{...v,x:x+step*list.indexOf(v)}:v)})
 }
 function copyMany(){
 let ids=new Map(sel.map(k=>[k,uid()])),g=uid()
 let copies=a.filter(v=>ids.has(v.id)).map(v=>({...v,id:ids.get(v.id),group:sel.length>1?g:null,x:v.x+32,y:v.y+110,lock:false}))
 commit({...scene,a:[...a,...copies],edges:[...edges,...edges.filter(p=>p.every(x=>ids.has(x))).map(p=>p.map(x=>ids.get(x)))]});L([...ids.values()])
 }
 function down(e,k){let p=xy(e),pick=k?(e.shiftKey?[...new Set([...sel,...group(k)])]:sel.includes(k)?sel:group(k)):[]
 if(pen==='连线'&&k&&one&&k!==one.id){commit({...scene,edges:[...edges,[one.id,k]]});F('选择');L([k]);return}
 L(pick);svg.current.setPointerCapture(e.pointerId);drag.current={p,pick,scene,pan,at:[e.clientX,e.clientY],kind:pen==='框选'?'box':['画笔','荧光笔'].includes(pen)?'ink':pen==='平移'||!k?'pan':'move',pts:[p]}}
 function move(e){let d=drag.current;if(!d)return
 let [x,y]=xy(e)
 if(d.kind==='box'){
 let left=Math.min(x,d.p[0]),top=Math.min(y,d.p[1]),width=Math.abs(x-d.p[0]),height=Math.abs(y-d.p[1])
 Q({x:left,y:top,width,height});L([...new Set(a.filter(v=>v.x+210>left&&v.x<left+width&&v.y+94>top&&v.y<top+height).flatMap(v=>group(v.id)))])
 }else if(d.kind==='pan')P([d.pan[0]+e.clientX-d.at[0],d.pan[1]+e.clientY-d.at[1]])
 else if(d.kind==='ink'){d.pts.push([x,y]);S({...scene,ink:[...d.scene.ink,{pts:d.pts,highlight:pen==='荧光笔'}]})}
 else S({...scene,a:d.scene.a.map(v=>d.pick.includes(v.id)&&!v.lock?{...v,x:Math.round((v.x+x-d.p[0])/8)*8,y:Math.round((v.y+y-d.p[1])/8)*8}:v)})}
 function fit(){let b=svg.current.getBoundingClientRect(),xs=a.map(v=>v.x),ys=a.map(v=>v.y);if(!xs.length)return
 let z=Math.max(.02,Math.min(1.4,(b.width-50)/(Math.max(...xs)-Math.min(...xs)+210),(b.height-50)/(Math.max(...ys)-Math.min(...ys)+94)));Z(z);P([24-z*Math.min(...xs),24-z*Math.min(...ys)])}
 if(version===null)return <p>读取高级画布…</p>
 return <div className="studio30" data-dirty={dirty}><div className="nbBar"><strong>{n.title}</strong><span>{dirty?'未保存':'已保存'}</span><button className="primary" onClick={()=>run(save)}>保存高级画布</button><B doit={()=>export25(svg.current)}>导出 SVG</B><small>Shift 多选 · 空白处平移</small></div>
 <div className="row bar25">{['选择','框选','画笔','荧光笔','橡皮','平移','连线'].map(k=><B key={k} c={pen===k?'on':''} doit={()=>F(k)}>{k}</B>)}<B doit={()=>L(a.map(v=>v.id))}>全选图层</B><B doit={()=>add('卡片')}>＋ 卡片</B><B doit={()=>add('判断')}>◇ 判断</B><B doit={()=>add('便签')}>便签</B><B doit={()=>undo(past,future)}>撤销</B><B doit={()=>undo(future,past)}>重做</B><B doit={()=>Z(Math.max(.1,zoom/1.2))}>−</B><B doit={fit}>适应 {Math.round(zoom*100)}%</B><B doit={()=>Z(Math.min(4,zoom*1.2))}>＋</B></div>
 <div className="grid25"><svg ref={svg} className="plane25" xmlns="http://www.w3.org/2000/svg" onPointerDown={e=>down(e)} onPointerMove={move} onLostPointerCapture={()=>{let d=drag.current;Q(null);drag.current=null;if(d&&d.scene!==scene)commit(scene,d.scene)}}>
 <g transform={'translate('+pan.join(' ')+') scale('+zoom+')'}><defs><marker id="tip" markerWidth="7" markerHeight="7" refX="7" refY="3" orient="auto"><path d="M0 0L7 3L0 6Z" fill="#a386ea"/></marker></defs>
 {edges.map(([u,v],i)=>{let x=find(u),y=find(v);return x&&y&&<path key={i} d={wire25(x,y)} stroke="#a386ea" strokeWidth="2" fill="none" markerEnd="url(#tip)"/>})}
 {ink.map((pts,i)=><polyline key={i} points={(pts.pts||pts).join(' ')} stroke={pts.highlight?'#ffe684':'#bb83ff'} strokeOpacity={pts.highlight?.45:1} strokeWidth={pts.highlight?18:3} onPointerDown={e=>{if(pen==='橡皮'){e.stopPropagation();commit({...scene,ink:ink.filter((_,j)=>j!==i)})}}} fill="none"/>)}
 {a.map(v=><g key={v.id} transform={'translate('+v.x+' '+v.y+')'} onPointerDown={e=>{e.stopPropagation();down(e,v.id)}} style={{cursor:'grab'}}><rect width="210" height="94" rx={v.kind==='判断'?45:12} fill={v.kind==='便签'?'#554023':'#242032'} stroke={sel.includes(v.id)?'#d4baff':v.color} strokeWidth={sel.includes(v.id)?3:1}/><text fill="#bca9ef" x="22" y="23" fontSize="11">{v.kind}{v.lock?' · 锁定':''}</text>{[0,1,2].map(i=><text key={i} x="22" y={44+i*18} fill="white" fontSize="13">{v.t.slice(i*12,i*12+12)}</text>)}</g>)}{rect&&<rect {...rect} fill="#9764ef30" stroke="#ae89ff" strokeDasharray="5 3"/>}</g></svg>
 <div className="layer30"><strong>图层与属性</strong><details><summary>模板与文件</summary><B doit={tree}>根据来源排版</B><B doit={()=>download('工作画布.json',JSON.stringify(scene))}>保存可编辑文件</B><label>导入画布<input type="file" accept=".json" onChange={e=>loadScene(e.target.files[0])}/></label></details><select aria-label="引用来源" value={source} onChange={e=>H(e.target.value)}>{sources.map(x=><option key={x.id} value={x.id}>{x.title}</option>)}</select><B doit={()=>add('来源',source)}>插入引用</B>
 <B doit={()=>{commit({...scene,a:a.map((x,i)=>x.lock?x:{...x,x:36+245*(i%3),y:36+132*Math.floor(i/3)})});Z(.85);P([0,0])}}>网格排列</B>
 <small>已选择 {sel.length} / {a.length}</small>
 {sel.length>1&&<><B doit={()=>change({group:uid()})}>编组</B><B doit={spread}>水平分布</B><B doit={copyMany}>复制选区</B></>}
 {sel.some(k=>find(k)?.group)&&<B doit={()=>change({group:null})}>取消编组</B>}
 {one&&<><textarea disabled={one.lock} aria-label="节点文字"  value={one.t} onChange={e=>commit({...scene,a:a.map(v=>v===one?{...v,t:e.target.value}:v)})}/><input type="color" value={one.color} onChange={e=>change({color:e.target.value})}/><B doit={()=>change({lock:!one.lock})}>{one.lock?'解锁':'锁定'}</B><B doit={()=>change({y:one.y})}>顶对齐</B><B doit={()=>change({x:one.x})}>左对齐</B><B doit={()=>{let z={...one,id:uid(),x:one.x+30,y:one.y+30,lock:false};commit({...scene,a:[...a,z]});L([z.id])}}>复制节点</B><B doit={()=>commit({...scene,edges:edges.filter(pair=>!pair.includes(one.id))})}>断开连线</B><B doit={()=>commit({...scene,a:[...a.filter(x=>x!==one),one]})}>置顶</B><B doit={()=>{commit({...scene,a:a.filter(v=>v.lock||!sel.includes(v.id)),edges:edges.filter(pair=>!pair.some(k=>sel.includes(k)&&!find(k)?.lock))});L([])}}>删除选中</B>{one.src&&any(one.src)&&<B doit={()=>run(async()=>{if(dirty)await save();await open(any(one.src))})}>返回来源</B>}<B doit={()=>task(one.t,one.src||id)}>转待办</B><B doit={()=>run(async()=>{
 if(!one.t.trim())throw Error('请先填写节点文字')
 if(dirty)await save()
 await append(one.t);notify('已追加到当前笔记，可在知识库共享后供 Agent 召回')
 })}>追加到笔记</B></>}
 {a.map(v=><B key={v.id} c={sel.includes(v.id)?'on':''} doit={()=>L(group(v.id))}>{v.t.slice(0,14)}</B>)}</div></div></div>}
