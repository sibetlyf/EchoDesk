import {PanelLeft,House,NotebookText,Workflow,SunMoon,BookOpen,Video,
        NotebookPen,LayoutGrid,AudioLines,Search,Mic,Settings2} from 'lucide-react'

type NavEntry = [string,string,typeof House]
type Props = {page:string;notes:{id:number;title:string}[]}
const nav:NavEntry[]=[['hub','首页',House],['library','会议库',BookOpen],['video','视频笔记',Video],['notes','笔记与知识',NotebookPen],['board','工作台',LayoutGrid],['agentCenter','会议 Agent',Workflow]]
const extra:NavEntry[]=[['capture19','速记',NotebookPen],['detect','会议检测',AudioLines],['search','跨会检索',Search],['voice','语音与声纹',Mic],['settings','设置',Settings2]]
const navItem=(page:string)=>([key,name,Icon]:NavEntry)=><button key={key} aria-label={name} title={name} data-action={key} aria-current={(page==='meeting'?'hub':page)===key?'page':undefined}><Icon size={17}/><span>{name}</span></button>
export function Navigation({page,notes}:Props){
 return (<><div className="logo"><em><AudioLines/></em><b>回声</b><button aria-label="收起或展开左栏" data-action="rail"><PanelLeft size={16}/></button></div>{nav.map(navItem(page))}
 {page==='notes'&&<>{navItem(page)(['knowledge12','知识库',BookOpen])}{!document.body.classList.contains('minimal30')&&['收件箱','高级画布','插件','Git 同步'].map(k=><button key={k} title={k} data-action="noteTool22" data-id={k}><Workflow size={15}/><span>{k}</span></button>)}</>}
 {notes.length>0&&!document.body.classList.contains("minimal30")&&<section className="recent22"><small>最近笔记</small>{notes.slice(0,3).map(n=><button key={n.id} title={n.title} data-action="openNote" data-id={n.id}><NotebookText size={14}/><span>{n.title||'未命名笔记'}</span></button>)}</section>}
 <small className="more22">更多工具</small>{extra.map(navItem(page))}<button data-action="appearance" title="外观与字体"><SunMoon size={17}/><span>外观与字体</span></button></>)
}
