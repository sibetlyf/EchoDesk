const listeners=new Set()
export function subscribe(fn){listeners.add(fn);return ()=>listeners.delete(fn)}
export function publish(level){
 const at=Date.now()
 const speech={at,phase:(at%900)/900,drive:Math.min(1,level/65),speaking:level>2}
 for(const emit of listeners)emit({speech})
}