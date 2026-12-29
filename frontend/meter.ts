import type { SpeechAnchor } from './yogurt/speechWave'
type Listener = (packet: { speech: SpeechAnchor }) => void
const listeners = new Set<Listener>()
export function subscribe(fn:Listener){listeners.add(fn);return ()=>{listeners.delete(fn)}}
export function publish(level:number){
 const at=Date.now()
 const speech={at,phase:(at%900)/900,drive:Math.min(1,level/65),speaking:level>2}
 for(const emit of listeners)emit({speech})
}