import {useEffect,useRef,useState} from 'react'
import * as THREE from 'three'

export function Core({compact=false}:{compact?:boolean}){
  const host=useRef<HTMLDivElement>(null),[fallback,setFallback]=useState(false)
  useEffect(()=>{
    const el=host.current;if(!el)return
    let renderer:THREE.WebGLRenderer
    try{renderer=new THREE.WebGLRenderer({alpha:true,antialias:true,powerPreference:'low-power'})}catch{setFallback(true);return}
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.6));el.appendChild(renderer.domElement)
    const scene=new THREE.Scene(), camera=new THREE.PerspectiveCamera(37,1,.1,100)
    camera.position.set(0,0,7.7)
    const group=new THREE.Group();scene.add(group)
    const wire=new THREE.Mesh(new THREE.IcosahedronGeometry(1.2,3),new THREE.MeshBasicMaterial({color:0x00d9ff,wireframe:true,transparent:true,opacity:.23}));group.add(wire)
    const inner=new THREE.Mesh(new THREE.IcosahedronGeometry(.94,2),new THREE.MeshBasicMaterial({color:0x8b5cf6,wireframe:true,transparent:true,opacity:.3}));group.add(inner)
    const shell=new THREE.Mesh(new THREE.SphereGeometry(1.16,32,24),new THREE.MeshBasicMaterial({color:0x083850,transparent:true,opacity:.2}));group.add(shell)
    const radii=[1.50,1.85,2.12]; const rings=radii.map((r,i)=>{
      const mesh=new THREE.Mesh(new THREE.TorusGeometry(r,.009,8,160),new THREE.MeshBasicMaterial({color:i===1?0x8b5cf6:0x00e5ff,transparent:true,opacity:.8-i*.16}));mesh.rotation.set(.8+i*.48,.4+i*.4,.6+i*.5);group.add(mesh);return mesh
    })
    const pts:number[]=[];const nodes:number[]=[];for(let i=0;i<260;i++){const a=i*2.399963229728653,b=Math.acos(1-2*(i+.5)/260),r=1.22;pts.push(r*Math.sin(b)*Math.cos(a),r*Math.sin(b)*Math.sin(a),r*Math.cos(b));if(i%12===0)nodes.push(...pts.slice(-3))}
    const particleGeo=new THREE.BufferGeometry();particleGeo.setAttribute('position',new THREE.Float32BufferAttribute(pts,3));group.add(new THREE.Points(particleGeo,new THREE.PointsMaterial({color:0x93fbff,size:.027,transparent:true,opacity:.9})))
    const linePositions:number[]=[];for(let i=0;i<nodes.length-6;i+=3)linePositions.push(...nodes.slice(i,i+3),...nodes.slice(i+3,i+6));const linesGeo=new THREE.BufferGeometry();linesGeo.setAttribute('position',new THREE.Float32BufferAttribute(linePositions,3));group.add(new THREE.LineSegments(linesGeo,new THREE.LineBasicMaterial({color:0x7bbaff,transparent:true,opacity:.4})))
    const dust:number[]=[];for(let i=0;i<240;i++){const a=i*2.39996,b=(i%67)/67,r=2.5+(i%13)*.045;dust.push(Math.cos(a)*r,Math.sin(a)*r,(b-.5)*3)}const dustGeo=new THREE.BufferGeometry();dustGeo.setAttribute('position',new THREE.Float32BufferAttribute(dust,3));const particles=new THREE.Points(dustGeo,new THREE.PointsMaterial({color:0x72c7fd,size:.018,transparent:true,opacity:.55}));scene.add(particles)
    const resize=()=>{const w=el.clientWidth,h=el.clientHeight;if(!w||!h)return;renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix()};const ro=new ResizeObserver(resize);ro.observe(el);resize()
    let tx=0,ty=0;const pointer=(e:PointerEvent)=>{const r=el.getBoundingClientRect();tx=(e.clientX-r.left-r.width/2)/r.width;ty=(e.clientY-r.top-r.height/2)/r.height};el.addEventListener('pointermove',pointer)
    const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;let raf=0,last=0;const animate=(t:number)=>{raf=requestAnimationFrame(animate);if(t-last<32)return;last=t;if(!reduced){group.rotation.y=t*.00018;wire.rotation.x=t*.00012;inner.rotation.y=-t*.00025;rings.forEach((r,i)=>{r.rotation.z=t*.00018*(i%2?-1:1)+i});particles.rotation.z=t*.00003;camera.position.x+=(tx*.6-camera.position.x)*.04;camera.position.y+=(-ty*.6-camera.position.y)*.04;camera.lookAt(0,0,0)}renderer.render(scene,camera)};raf=requestAnimationFrame(animate)
    return()=>{cancelAnimationFrame(raf);ro.disconnect();el.removeEventListener('pointermove',pointer);scene.traverse(obj=>{const m=obj as THREE.Mesh;if(m.geometry)m.geometry.dispose();if(m.material){const mats=Array.isArray(m.material)?m.material:[m.material];mats.forEach(x=>x.dispose())}});renderer.dispose();renderer.domElement.remove()}
  },[])
  return <div className={'core-shell '+(compact?'compact':'')}><div className="core-grid"/><div ref={host} className="core-canvas"/>{fallback&&<div className="fallback-orb"/>}<div className="scan-line"/><div className="core-label"><span className="pulse"/> JARVIS CORE <b>·</b> SANDBOX</div></div>
}
