import {lazy,Suspense,useEffect,useRef,useState} from 'react'
const ParticleCore=lazy(()=>import('./Core').then(m=>({default:m.Core})))
export function Core({compact=false}:{compact?:boolean}){
 const host=useRef<HTMLDivElement>(null),[visible,setVisible]=useState(false)
 useEffect(()=>{
  const el=host.current;if(!el)return
  const io=new IntersectionObserver(([entry])=>{if(entry.isIntersecting){setVisible(true);io.disconnect()}},{rootMargin:'80px'})
  io.observe(el);return()=>io.disconnect()
 },[])
 const fallback=<div className={'core-shell '+(compact?'compact':'')}><div className="fallback-orb" aria-hidden="true"/><div className="core-label">JARVIS CORE · SANDBOX</div></div>
 return <div ref={host} className={'visual-host '+(compact?'visual-compact':'')}>{visible?<Suspense fallback={fallback}><ParticleCore compact={compact}/></Suspense>:fallback}</div>
}
