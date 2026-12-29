// Source: Yogurt shared/transcript.ts and renderer/src/components/Transcript.tsx.
import {memo,useRef} from 'react'
type LiveSaid={track:string,startMs?:number,words:{text:string,glue:boolean}[]}
export function stableKeys(prev: string[], prevKeys: number[], next: string[], nextKey: number): { keys: number[]; next: number } {
  let at = 0, best = 0
  for (let d = 0; d < prev.length; d++) {
    if (prev[d] !== next[0]) continue
    let run = 0
    while (d + run < prev.length && run < next.length && prev[d + run] === next[run]) run++
    if (run >= best) { best = run; at = d }
  }
  let n = nextKey
  const keys = next.map((_, i) => (at + i < prevKeys.length ? prevKeys[at + i] : n++))
  return { keys, next: n }
}
export function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = String(s % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`
}
export function LiveWords({ said }: { said: LiveSaid }) {
  const keys = useRef<{ words: string[]; keys: number[]; next: number }>({ words: [], keys: [], next: 0 })
  const texts = said.words.map((w) => w.text)
  const k = stableKeys(keys.current.words, keys.current.keys, texts, keys.current.next)
  keys.current = { words: texts, keys: k.keys, next: k.next }
  return (
    <span data-testid="transcript-partial" data-track={said.track} data-start={said.startMs} aria-live="off" className="live-words">
      {said.words.map((w, i) => <span key={k.keys[i]} className="live-word">{i === 0 || w.glue ? w.text : ` ${w.text}`}</span>)}
      <span className="live-dots" aria-hidden="true"><i /><i /><i /></span>
    </span>
  )
}
type Line = { id:number; speaker:string|null; score?:number|null; text:string; start:number; track:string }
const fields: (keyof Line)[] = ['id','speaker','score','text','start','track']
const Row=memo(function Row({line:l,live}:{line:Line;live:boolean}){
 const time=clock(l.start/16)
 const name=l.speaker||(l.track==='mic'?'本机麦克风':l.track==='system'?'系统回放':'未识别')
 const playable=l.track!=='text'&&!live
 return <div className="line line-in" id={'line'+l.id} data-testid="transcript-line" data-track={l.track} data-start={l.start/16}>
  <div className="row"><b>{name}</b>
  {l.track==='text'?<small>文字记录</small>:<>
   <button className="link" data-action="play" data-id={l.id} disabled={!playable} aria-label={'从 '+time+' 回放'}>▶ <time data-testid="transcript-time">{time}</time></button>
   {l.score!=null&&<small>相似度 {l.score}</small>}
   <button className="link" data-action="starLine" data-id={l.id}>收藏</button>{playable&&<button className="link" data-action="extract" data-id={l.id}>提取并保存声纹</button>}
  </>}
  </div>
  <p data-testid="transcript-text">{l.text}</p>
 </div>
},(a,b)=>a.live===b.live&&fields.every(k=>a.line[k]===b.line[k]))
export function Transcript({lines,live}:{lines:Line[];live:boolean}){
 return lines.length?lines.map(l=><Row key={l.id} line={l} live={live}/>):<div className="empty">{live?'等待语音片段…':'暂无转录文字'}</div>
}
export function Partial({partial}:{partial:Record<string,string>}){
 return Object.entries(partial).filter(([,text])=>text).map(([track,text])=>{
 const words=Array.from(String(text),value=>({text:value,glue:true}))
 return <div key={track}><small>{track==='mic'?'麦克风':'系统回放'}　</small><LiveWords said={{words,track}}/></div>
 })
}
