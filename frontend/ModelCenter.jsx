import {createPortal} from 'react-dom'
import {useEffect,useState,useRef} from 'react'
import {Download,Pause,CheckCircle2,AudioLines,ChevronDown} from 'lucide-react'

export function asrName(id){
 if(id?.startsWith('whisper-'))return 'Whisper '+id[8].toUpperCase()+id.slice(9)
 return id?.startsWith('paraformer')?'Paraformer 中文':'SenseVoice Small'
}
const hints={sensevoice:'中英日韩粤 · 短句优先',tiny:'多语言 · 轻量',base:'多语言 · 日常听写',small:'多语言 · 均衡',medium:'多语言 · 适合离线整理',turbo:'多语言 · 大模型，建议先试录',zh:'普通话 · 仅中文'}
const phase={pausing:'暂停中',checking:'试运行中',queued:'等待中',paused:'已暂停',missing:'文件缺失',error:'安装失败'}
const busy=m=>['downloading','queued','checking','pausing'].includes(m.state)
const mb=n=>Math.round(n/1048576)+' MB'
function Punctuation({request}){
 const [data,D]=useState({}),[busy,B]=useState(false)
 async function run(body){
  B(true)
  try{D(await request('models/punctuation',body))}catch(e){D({error:e.message})}finally{B(false)}
 }
 useEffect(()=>{run()},[])
 useEffect(()=>{if(data.active&&!busy){const handle=setTimeout(()=>run(),1200);return()=>clearTimeout(handle)}},[data,busy])
 return <details><summary>中文可读稿 · CT-Transformer 标点恢复　{data.ready?'已安装':'可选 62 MB'}</summary>
 <p>在本机补全中文标点，保留原始录音和逐字稿。安装后在「语音」中开启中文可读稿。</p>
 {!data.ready&&<><button disabled={busy||data.active} type="button" onClick={()=>run({download:true})}>下载标点模型</button>
 <label>导入官方 int8 压缩包<input type="file" accept=".bz2" disabled={busy||data.active} onChange={e=>{
 const file=e.target.files[0];if(!file)return
 const form=new FormData();form.append('file',file);run(form);e.target.value=''
 }}/></label></>}
 {data.active&&<progress value={data.received} max={data.size}/>}<small role="status">{data.error}</small></details>
}
export function ModelCenter({settings,request}){
 const [models,setModels]=useState([]),[err,error]=useState('')
 const [choices,choose]=useState({asr:settings.asr,dictationAsr:settings.dictationAsr})
 const sequence=useRef(0)
 async function reload(path='',body){
  const seq=++sequence.current
  try{
   const data=await request('models/asr'+path,body)
   if(seq===sequence.current){setModels(data.items);error('')}
  }catch(e){if(seq===sequence.current)error(e.message)}
 }
 useEffect(()=>{const sync=()=>reload();sync();window.addEventListener('echo-models',sync);return ()=>{sequence.current++;window.removeEventListener('echo-models',sync)}},[])
 useEffect(()=>{
  if(models.some(busy)&&!err){
   const timer=setTimeout(()=>reload(),1300)
   return ()=>clearTimeout(timer)
  }
 },[models,err])
 const [sample,setSample]=useState(null),[testing,test]=useState(false),[results,result]=useState([])
 async function audition(){
  test(true);result([])
  const form=new FormData()
  const fields=document.getElementById('config').elements
  form.set('file',sample)
  form.set('language',fields.language.value)
  form.set('dictionary',fields.dictionary.value)
  for(const id of new Set(Object.values(choices))){
   form.set('model',id)
   let message
   try{
    const {text,seconds,elapsed}=await request('models/asr/preview',form)
    message=seconds+' 秒音频 · 耗时 '+elapsed+' 秒 · '+(text||'未检出语音')
   }catch(e){message=e.message}
   result(previous=>[...previous,{id,message}])
  }
  test(false)
 }
 const usable=models.filter(m=>m.state==='ready')
 return <article className="modelCard">
  <h2><AudioLines size={18}/>本地语音模型 <small>{usable.length} / {models.length} 可用</small></h2>
  {err&&<div role="alert">{err} <button type="button" onClick={()=>reload()}>重试</button></div>}
  {Object.entries({asr:'会议转录',dictationAsr:'全局听写与语音提问'}).map(([key,title])=>
   <label key={key}>{title}<select name={key} value={choices[key]} onChange={e=>choose({...choices,[key]:e.target.value})}>
    {!usable.some(m=>m.id===choices[key])&&<option disabled value={choices[key]}>{models.length?'模型不可用，请重新选择':'正在检查…'}</option>}
    {usable.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}
   </select></label>)}
  <small>云端转写开启时，会议转录选择用于本地复核。全局听写可单独启用云转写。</small>
  {createPortal(<article className="modelCard">
   <h2>可选转写模型 · Whisper 与 Paraformer</h2><Punctuation request={request}/>
   <details className="audition"><summary><ChevronDown size={15}/>用同一段音频对比所选模型</summary>
    <small>选择 30 秒以内的 WAV 或 FLAC 文件。只在本机试转，不创建会议。首次试转包含加载时间。</small>
    <div className="row"><input type="file" aria-label="试转音频" accept=".wav,.flac" disabled={testing} onChange={e=>{setSample(e.target.files[0]);result([])}}/>
    <button type="button" disabled={!sample||testing} onClick={audition}>{testing?'识别中…':'开始试转'}</button></div>
    <div aria-live="polite">{results.map(r=><p key={r.id}><b>{asrName(r.id)}</b>　{r.message}</p>)}</div>
   </details>
   <div className="catalogGrid">
   {models.filter(m=>m.id!=='sensevoice').map(m=>{
    const downloading=m.state==='downloading', percent=Math.min(100,Math.floor((m.done||0)*100/m.size))
    return <div className="asrItem" key={m.id}>
     <div><strong>{m.name}</strong>
      <small>{hints[m.id.split('-')[1]||m.id]} · {mb(m.size)}</small>
      {(downloading||m.state==='paused')&&<progress aria-label={m.name} value={percent} max="100"/>}
      {m.error&&<small role="alert">{m.error}</small>}
     </div>
     {m.state==='ready'?<span className="good"><CheckCircle2 size={14}/>可用</span>:
       <div className="asrAction"><small>{downloading?percent+'%':phase[m.state]}</small>
        {!['checking','missing','pausing'].includes(m.state)&&<button type="button" aria-label={m.name+(busy(m)?' 暂停':' 下载')} onClick={()=>reload('/'+m.id+'/'+(busy(m)?'pause':'install'),{})}>
         {busy(m)?<Pause size={14}/>:<Download size={14}/>}{busy(m)?'暂停':m.done?'继续':'下载'}
        </button>}
       </div>}
    </div>
   })}
   </div><small>从 Hugging Face 获取量化模型。校验和加载测试通过后才可选择。</small>
  </article>,document.getElementById('catalog'))}
 </article>
}
export function LanguageCatalog({request}){
 const [data,set]=useState({items:[]}), [error,report]=useState('')
 const [confirm,setConfirm]=useState('')
 const active=data.items.some(m=>m.busy)
 async function load(name){
  try{
   const next=await request(name?'models/llm/install':'models/llm',name?{name}:undefined)
   set(next);report('');setConfirm('')
  }catch(e){report(e.message)}
 }
 useEffect(()=>{const sync=()=>load();sync();window.addEventListener('echo-models',sync);return ()=>window.removeEventListener('echo-models',sync)},[])
 useEffect(()=>{
  if(active&&!error){
   const timer=setTimeout(()=>load(),1700)
   return ()=>clearTimeout(timer)
  }
 },[data,error])
 return <details open>
  <summary>可用模型{active?' · 下载中':''}</summary>
  <small>通过本机 Ollama 下载。选择后先测试连接，再保存设置。</small>
  {data.items.map(m=><div className="asrItem" key={m.name}>
    <div>{m.name}<small>约 {m.gb} GB　{m.status||'未安装'}</small></div>
    {m.ready?<button type="button" data-action={m.name==='qwen2.5:1.5b'?'useQwen':'pickModel'} data-id={JSON.stringify({name:m.name,endpoint:data.endpoint})}>选用</button>:
    confirm===m.name?<div className="asrAction"><button type="button" onClick={()=>setConfirm('')}>取消</button><button type="button" onClick={()=>load(m.name)}>确认下载</button></div>:
    <button type="button" data-model={m.name} disabled={active} onClick={()=>setConfirm(m.name)}>{m.busy?'下载中':'下载'}</button>}
  </div>)}
  {error&&<div role="alert">{error}<button type="button" onClick={()=>load()}>刷新</button></div>}
 </details>
}
