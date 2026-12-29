import React,{useState,useEffect,useRef} from 'react'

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
   }else{set(data);T('已安装')}
  }catch(e){write(e.message)}finally{lock(false)}
 }
 return <div className="plugins30">
 <div className="nbBar">{['已安装','发现'].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>T(t)}>{t}</button>)}<button disabled={busy} className="primary" onClick={()=>input.current.click()}>导入插件</button><input hidden type="file" ref={input} accept=".notegen-plugin,.zip" onChange={e=>{
  const f=e.target.files[0];e.target.value='';if(!f)return
  if(f.size>3000000)return write('请选择 3 MB 以内的插件包')
  const data=new FormData();data.append('file',f);Q('');act(data)
 }}/></div>
 <p>只读当前文稿 · 手动执行 · 不提供网络、文件或系统权限。导入会核对包内散列，未验证发布者签名。请只启用可信来源。</p>
 {tab==='发现'?<article><strong>NoteGen 桌面插件 · 写作统计</strong><p>支持编辑器统计、文稿快照、布尔偏好和命令结果。请从 NoteGen 官方渠道取得 .notegen-plugin 文件后导入。更新同名包将重置授权和偏好。</p></article>:<>
 <input placeholder="搜索已安装插件" value={search} onChange={e=>Q(e.target.value)}/>
 {!list.length&&<p>还没有插件。导入后可查看权限、设置和命令。</p>}
 {list.filter(x=>(x.name+x.id).toLowerCase().includes(search.toLowerCase())).map(p=><article key={p.id}><div className="nbBar"><strong>{p.name}</strong><small>{p.version}</small>
 <button disabled={busy} onClick={()=>act({op:'enable',id:p.id,value:!p.enabled})}>{p.enabled?'停用':'允许读取并启用'}</button>
 <button disabled={busy} onClick={()=>confirm('移除 '+p.name+' 和偏好？')&&act({op:'delete',id:p.id})}>卸载</button></div>
 <p>{p.description}</p><small>{p.id} · SHA-256 {p.digest.slice(0,16)}</small>
 {p.fields.map(f=><label key={f.key}><input type="checkbox" disabled={busy} checked={p.prefs[f.key]??f.value} onChange={e=>act({op:'settings',id:p.id,fields:{...p.prefs,[f.key]:e.target.checked}})}/>{f.title}</label>)}
 <div className="nbBar">{p.commands.map(c=><button disabled={busy||!p.enabled||!doc.id} key={c.id} onClick={()=>act({op:'run',id:p.id,digest:p.digest},c.id)}>{c.title}</button>)}</div></article>)}</>}
 <pre aria-live="polite">{busy?'处理中…':result}</pre></div>
}
