import React,{useEffect,useState} from 'react'

// NoteGen renderer protocol v1. The opaque frame has neither a host API nor DOM access to the editor.
export function draw(pkg,language,source,signal){
 return new Promise((resolve,reject)=>{
  const frame=document.createElement('iframe')
  const channel=new MessageChannel(),loader=new MessageChannel()
  const token=crypto.randomUUID(),requestId=crypto.randomUUID()
  const timer=setTimeout(()=>finish(Error('图表渲染超时')),16000)
  const abort=()=>finish(Error('已取消'))
  function finish(error,value){
   clearTimeout(timer)
   signal.removeEventListener('abort',abort)
   channel.port1.close();loader.port1.close();frame.remove()
   if(error)reject(error)
   else resolve(value)
  }
  if(signal.aborted)return abort()
  signal.addEventListener('abort',abort,{once:true})
  frame.hidden=true
  frame.setAttribute('sandbox','allow-scripts')
  frame.src='/renderer-frame'
  frame.onload=()=>frame.contentWindow.postMessage({script:pkg.script},'*',[loader.port2])
  loader.port1.onmessage=()=>frame.contentWindow.postMessage(
   {type:'notegen:code-block-renderer-init',protocol:1,token},'*',[channel.port2])
  channel.port1.onmessage=({data:m})=>{
   if(m.type==='renderer.ready'&&m.token===token){
    channel.port1.postMessage({type:'host.render',request:{requestId,source,language,
      locale:'zh-CN',theme:document.body.classList.contains('day')?'light':'dark'}})
   }else if(m.type==='renderer.readAsset'){
    const asset=Object.hasOwn(pkg.assets,m.path)?pkg.assets[m.path]:null
    const result=asset?Uint8Array.from(atob(asset),c=>c.charCodeAt(0)):null
    channel.port1.postMessage({type:'host.asset',id:m.id,result},result?[result.buffer]:[])
   }else if(m.type==='renderer.result'&&m.requestId===requestId){
    if(m.result?.type!=='svg'||typeof m.result.svg!=='string'||m.result.svg.length>2097152)
     return finish(Error(m.error||'未生成有效图表'))
    // Only display an inert image. Never insert plugin markup in the application.
    finish(null,new Blob([m.result.svg],{type:'image/svg+xml'}))
   }
  }
  document.body.appendChild(frame)
 })
}

export function Diagram({plugin,language,source,json}){
 const [url,show]=useState(''),[error,report]=useState(''),[revision,retry]=useState(0)
 useEffect(()=>{
  const job=new AbortController()
  let link
  report('');show('')
  json('note-plugins',{op:'render',id:plugin.id,language})
   .then(pkg=>draw(pkg,language,source,job.signal))
   .then(blob=>{if(!job.signal.aborted){link=URL.createObjectURL(blob);show(link)}})
   .catch(e=>{if(!job.signal.aborted)report(e.message)})
  return ()=>{job.abort();if(link)URL.revokeObjectURL(link)}
 },[source,language,plugin.id,revision])
 return <figure className="diagram24"><figcaption>{plugin.name}
 <button onClick={()=>retry(revision+1)}>重新渲染</button></figcaption>
 {url?<img alt={language+' 图表'} src={url}/>:<small>{error||'正在绘制…'}</small>}
 <details><summary>查看源码</summary><pre>{source}</pre></details></figure>
}
