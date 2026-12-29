import React,{useState,useEffect,useRef} from 'react'

const vars={background:['bg','nav'],foreground:['fg'],card:['panel'],primary:['ac'],secondary:['tint','hover'],mutedForeground:['sub'],border:['stroke']}
function theme(data){
 const body=document.body
 const palette=data?.colors?.[body.classList.contains('day')?'light':'dark']
 for(const [key,names] of Object.entries(vars))for(const name of names){
  if(palette?.[key])body.style.setProperty('--'+name,palette[key])
  else body.style.removeProperty('--'+name)
 }
}
function restore(){try{theme(JSON.parse(localStorage.echoTheme23||'null'))}catch{}}
function choose(value){
 if(value)localStorage.echoTheme23=JSON.stringify(value)
 else localStorage.removeItem('echoTheme23')
 restore()
}
if(document.body){
 restore()
 new MutationObserver(restore).observe(document.body,{attributes:true,attributeFilter:['class']})
}
function execute(pkg,command,settings,doc,worker){
 return new Promise((ok,no)=>{
  const w=worker.current=new Worker('/note-worker.js')
  const finish=(err,data)=>{clearTimeout(timer);w.terminate();worker.current=null;err?no(Error(err)):ok(data)}
  const timer=setTimeout(()=>finish('运行超时，已终止'),5000)
  w.onmessage=e=>finish(e.data.error,e.data.result)
  w.onerror=()=>finish('隔离运行环境加载失败')
  w.postMessage({plugin:pkg.id,locale:pkg.locale,commands:pkg.commands.map(c=>c.id),script:pkg.script,command,settings,text:doc.body,title:doc.title})
 })
}
export default function PluginShelf({json,doc}){
 const [list,set]=useState([]),[result,write]=useState(''),[busy,lock]=useState(false),worker=useRef(),input=useRef()
 const [tab,T]=useState('已安装'),[search,Q]=useState('')
 const [market,catalog]=useState([]),[filter,filterBy]=useState('全部')
 async function discover(refresh=false){
  T('发现');Q('');write('');lock(true)
  try{catalog(await call({op:'market',refresh}))}catch(e){write(e.message)}finally{lock(false)}
 }
 const call=body=>json('note-plugins',body)
 useEffect(()=>{call({op:'list'}).then(set).catch(e=>write(e.message));return()=>worker.current?.terminate()},[])
 async function act(body,command){
  lock(true);write('')
  try{
   const data=await call(body)
   if(command){
    const entry=list.find(x=>x.id===data.id)
    const prefs=Object.fromEntries(entry.fields.map(f=>[f.key,entry.prefs[f.key]??f.value]))
    const output=await execute(data,command,prefs,doc,worker)
    write(output)
   }else{
     window.dispatchEvent(new Event('pluginsChanged'))
     const current=JSON.parse(localStorage.echoTheme23||'null')
     if(current&&!data.some(x=>x.enabled&&x.digest===current.digest))choose(null)
     set(data);T('已安装')
   }
  }catch(e){write(e.message)}finally{lock(false)}
 }
 return <div className="plugins30">
 <div className="nbBar">{['已安装','发现'].map(t=><button key={t} aria-pressed={tab===t} disabled={busy} onClick={()=>t==='发现'?discover():T(t)}>{t}</button>)}<button disabled={busy} className="primary" onClick={()=>input.current.click()}>导入插件</button><input hidden type="file" ref={input} accept=".notegen-plugin,.zip" onChange={e=>{
  const f=e.target.files[0];e.target.value='';if(!f)return
  if(f.size>3000000)return write('请选择 3 MB 以内的插件包')
  const data=new FormData();data.append('file',f);Q('');act(data)
 }}/></div>
 <p>市场验证官方目录签名与包摘要。本地导入只校验包内散列。命令需手动授权，主题无需读取笔记。</p>
 <pre aria-live="polite">{busy?'处理中…':result}</pre>
 {tab==='发现'?<>
 <div className="nbBar"><input placeholder="搜索 NoteGen 市场" value={search} onChange={e=>Q(e.target.value)}/>
 {['全部','兼容'].map(x=><button key={x} aria-pressed={x===filter} onClick={()=>filterBy(x)}>{x}</button>)}
 <button disabled={busy} onClick={()=>discover(true)}>刷新目录</button></div>
 {market.length>0&&<p>NoteGen 签名目录 · {market.length} 个插件 · {market.filter(x=>x.compatible).length} 个已验证兼容</p>}
 {market.filter(x=>(filter==='全部'||x.compatible)&&(x.name+x.description+x.id).toLowerCase().includes(search.toLowerCase())).sort((a,b)=>Number(b.compatible)-Number(a.compatible)).map(x=>{
 const installed=list.find(p=>p.id===x.id)
 return <article key={x.id}><div className="nbBar"><strong>{x.name}</strong><small>{x.version}</small>
 <button disabled={busy||!x.compatible||installed?.digest===x.digest} onClick={()=>{if(!installed||confirm('更新后需要重新授权，继续吗？'))act({op:'install',id:x.id,digest:x.digest})}}>{!x.compatible?'未适配':installed?.digest===x.digest?'已安装':installed?'更新':'安装'}</button></div><p>{x.description}</p><small>{x.permissions.join(' · ')||'扩展资源'} · {x.id}</small></article>})}</>:<>
 <input placeholder="搜索已安装插件" value={search} onChange={e=>Q(e.target.value)}/>
 {!list.length&&<p>还没有插件。导入后可查看权限、设置和命令。</p>}
 {list.filter(x=>(x.name+x.id).toLowerCase().includes(search.toLowerCase())).map(p=><article key={p.id}><div className="nbBar"><strong>{p.name}</strong><small>{p.version}</small>
 <button disabled={busy} onClick={()=>act({op:'enable',id:p.id,value:!p.enabled})}>{p.enabled?'停用':p.themes?'启用主题包':p.languages?'启用图表':'允许读取并启用'}</button>
 <button disabled={busy} onClick={()=>confirm('移除 '+p.name+' 和偏好？')&&act({op:'delete',id:p.id})}>卸载</button></div>
 <p>{p.description}</p><small>{p.id} · SHA-256 {p.digest.slice(0,16)}</small>
 {p.languages&&<p>在笔记中插入代码块，语言选择 {p.languages.join(' / ')}，切至「阅读」查看图表。</p>}
 {p.enabled&&p.themes&&<div className="nbBar"><button onClick={()=>choose(null)}>恢复回声配色</button>{p.themes.map(t=><button key={t.name} onClick={()=>choose({digest:p.digest,colors:t})}><span style={{color:t.dark.primary}}>●</span> {t.name}</button>)}</div>}
 {p.fields.map(f=><label key={f.key}><input type="checkbox" disabled={busy} checked={p.prefs[f.key]??f.value} onChange={e=>act({op:'settings',id:p.id,fields:{...p.prefs,[f.key]:e.target.checked}})}/>{f.title}</label>)}
 <div className="nbBar">{p.commands.map(c=><button disabled={busy||!p.enabled||!doc.id} key={c.id} onClick={()=>act({op:'run',id:p.id,digest:p.digest},c.id)}>{c.title}</button>)}</div></article>)}</>}
 </div>
}
