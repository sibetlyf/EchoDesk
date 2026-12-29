import variant from '@jitl/quickjs-singlefile-browser-release-sync'
import {newQuickJSWASMModuleFromVariant} from 'quickjs-emscripten-core'
self.onmessage=async({data:{plugin,locale,commands,script,command,text,title,settings}})=>{
 try{
 const wasm=await newQuickJSWASMModuleFromVariant(variant),vm=wasm.newContext()
 vm.runtime.setMemoryLimit(16*1024*1024)
 vm.runtime.setMaxStackSize(300*1024)
 const deadline=Date.now()+1100
 vm.runtime.setInterruptHandler(()=>Date.now()>deadline)
 const evalVM=(src,type='global')=>{let h=vm.unwrapResult(vm.evalCode(src,'entry.js',{type}));try{return vm.dump(h)}finally{h.dispose()}}
 evalVM(`${script}
 ;(async()=>{
 const handlers=new Map(),cmd=${JSON.stringify(command)},allowed=${JSON.stringify(commands||[command])},locale=${JSON.stringify(locale||{})}
 const settings=${JSON.stringify(settings||{})};const snapshot=Object.freeze({editorId:'editor',documentId:'doc',revision:1,composing:false,size:${text.length},text:${JSON.stringify(text)},title:${JSON.stringify(title)}})
 let preview='',last='',stub=()=>({dispose(){}})
 const context={plugin:{id:${JSON.stringify(plugin)}},signal:{aborted:false,addEventListener(){}},i18n:{t:key=>locale[key]||key},settings:{get:key=>settings[key],onDidChange:stub},ui:{statusBar:{update:async(id,s)=>{if(s.tooltip)last=s.tooltip}},showNotice:async s=>{preview=String(s)},openDialog:async d=>{preview=d.title+'\\n'+d.content.blocks.flatMap(b=>b.items.map(i=>i.label+' '+i.value)).join('\\n')}},commands:{handle(id,fn){if(!allowed.includes(id))throw Error('permission');handlers.set(id,fn);return stub()}},editor:{getTextSnapshot:async()=>snapshot,getActiveEditor:async()=>snapshot,onDidChangeActiveEditor:stub,onDidChangeContent:stub}}
 await activate(context)
 let result=await handlers.get(cmd)()
 if(typeof result!=='string')result=preview||last
 if(!result)throw Error()
 globalThis.result26=result.slice(0,120000)
 })().catch(()=>{globalThis.failed26=true})`,'module')
 for(let i=0;i<40;i++){let r=vm.runtime.executePendingJobs(32);if(r.error)throw Error();if(!r.value)break}
 const result=evalVM('globalThis.result26')
 if(typeof result!=='string')throw Error()
 vm.dispose()
 self.postMessage({result})
 }catch{self.postMessage({error:'运行失败，请检查命令、权限、返回值或资源限制。'})}
}
