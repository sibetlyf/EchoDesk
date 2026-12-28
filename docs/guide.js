const find=document.getElementById('find')
const sections=[...document.querySelectorAll('main section')]
const links=[...document.querySelectorAll('nav a')]
function refresh(){
 const key=find.value.trim().toLowerCase()
 let count=0
 sections.forEach((s,i)=>{
   const hide=!s.textContent.toLowerCase().includes(key)
   s.hidden=links[i].hidden=hide
   if(!hide)count++
 })
 document.getElementById('result').textContent=key?'匹配 '+count+' 个章节':''
 document.getElementById('empty').hidden=count>0
 window.scrollTo(0,0)
 active()
}
function active(){
 const visible=sections.filter(s=>!s.hidden)
 const selected=visible.filter(s=>s.getBoundingClientRect().top<=120).pop()||visible[0]
 for(const link of links){
  if(link.hash==='#'+selected?.id)link.setAttribute('aria-current','location')
  else link.removeAttribute('aria-current')
 }
}
document.querySelectorAll('a[href="#ch1"]').forEach(a=>a.addEventListener('click',()=>{
 if(find.value){find.value='';refresh()}
}))
find.oninput=refresh
document.getElementById('print').onclick=()=>{find.value='';refresh();window.print()}
document.getElementById('mode').onclick=()=>document.body.classList.toggle('day')
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&find.value){find.value='';refresh()}
 if(e.key==='/'&&document.activeElement!==find){e.preventDefault();find.focus()}
})
window.addEventListener('scroll',active,{passive:true})
active()
