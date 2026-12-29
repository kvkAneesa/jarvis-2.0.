import {useEffect,useRef,useState} from 'react'
import * as THREE from 'three'

// Original procedural particle sculpture. No external images or copied assets.
export function Core({compact=false}:{compact?:boolean}){
  const host=useRef<HTMLDivElement>(null),[fallback,setFallback]=useState(false)
  useEffect(()=>{
    const el=host.current;if(!el)return
    let renderer:THREE.WebGLRenderer
    try{renderer=new THREE.WebGLRenderer({alpha:true,antialias:true,powerPreference:'low-power'})}catch{setFallback(true);return}
    const low=compact||matchMedia('(max-width: 740px)').matches||(navigator.hardwareConcurrency||8)<=4;const dpr=Math.min(devicePixelRatio,low?1:1.5)
    renderer.setPixelRatio(dpr);renderer.setClearColor(0x000000,0);el.appendChild(renderer.domElement)
    const scene=new THREE.Scene(), camera=new THREE.PerspectiveCamera(38,1,.1,100)
    camera.position.set(0,0,6.3)
    const group=new THREE.Group();scene.add(group)
    const pts:number[]=[]
    // Equal-area spiral sampling keeps the shell dense without pole crowding.
    const count=compact?1200:low?3600:6800
    for(let i=0;i<count;i++){
      const a=i*2.399963229728653,z=1-2*(i+.5)/count,r=Math.sqrt(1-z*z)
      pts.push(r*Math.cos(a),z,r*Math.sin(a))
    }
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(pts,3))
    const shader=new THREE.ShaderMaterial({
      uniforms:{uTime:{value:0},uSize:{value:(compact?4.6:5.7)*dpr}},
      vertexShader:`
        uniform float uTime; uniform float uSize;
        varying vec3 vColor; varying float vAlpha;
        void main(){
          vec3 p=position;
          float wave=sin(p.x*4.5+uTime*.7)*cos(p.y*5.0-uTime*.9);
          float ripple=sin(p.z*6.5+p.y*4.0+uTime*.8);
          float radial=1.22+wave*.18+ripple*.075;
          vec3 deformed=p*radial;
          deformed.x+=sin(p.y*3.7+uTime*.6)*.11;
          deformed.y+=cos(p.z*3.2+uTime*.5)*.08;
          vec4 mv=modelViewMatrix*vec4(deformed,1.0);
          gl_Position=projectionMatrix*mv;
          gl_PointSize=uSize*(6.3/-mv.z);
          float mixY=smoothstep(-0.9,0.9,p.y+wave*.18);
          vec3 emerald=vec3(.047,.627,.443);
          vec3 mint=vec3(.631,.863,.827);
          vColor=mix(emerald,mint,mixY)+vec3(.075,.10,.085)*max(0.0,ripple);
          vAlpha=mix(.18,1.0,smoothstep(-.4,.8,deformed.z));
        }
      `,
      fragmentShader:`
        varying vec3 vColor; varying float vAlpha;
        void main(){
          float d=length(gl_PointCoord-.5);
          float a=1.0-smoothstep(.21,.50,d);
          if(a<.02)discard;
          gl_FragColor=vec4(vColor,a*vAlpha);
        }
      `,
      transparent:true,depthWrite:false,blending:THREE.AdditiveBlending
    })
    group.add(new THREE.Points(geometry,shader))
    const rings=[1.68,1.92].map((radius,i)=>{
      const mesh=new THREE.Mesh(new THREE.TorusGeometry(radius,.006,5,128),new THREE.MeshBasicMaterial({color:i===0?0xA1DCD3:0x2CD2AE,transparent:true,opacity:i===0?.25:.12}))
      mesh.rotation.set(.85+i*.66,.48,-.55+i*.8);scene.add(mesh);return mesh
    })
    const dust:number[]=[];for(let i=0;i<(compact?45:170);i++){
      const a=i*2.39996,r=2.15+(i%11)*.09;dust.push(Math.cos(a)*r,Math.sin(a)*r,((i%29)/29-.5)*2)
    }
    const dustGeo=new THREE.BufferGeometry();dustGeo.setAttribute('position',new THREE.Float32BufferAttribute(dust,3))
    const particles=new THREE.Points(dustGeo,new THREE.PointsMaterial({color:0xA1DCD3,size:.017,transparent:true,opacity:.5}));scene.add(particles)
    const resize=()=>{const w=el.clientWidth,h=el.clientHeight;if(!w||!h)return;renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();renderer.render(scene,camera)}
    const ro=new ResizeObserver(resize);ro.observe(el);resize()
    let tx=0,ty=0;const pointer=(e:PointerEvent)=>{const r=el.getBoundingClientRect();tx=(e.clientX-r.left-r.width/2)/r.width;ty=(e.clientY-r.top-r.height/2)/r.height}
    const leave=()=>{tx=0;ty=0};el.addEventListener('pointermove',pointer);el.addEventListener('pointerleave',leave)
    const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;let raf=0,last=0,visible=false,disposed=false
    const animate=(t:number)=>{raf=0;if(disposed||!visible||document.hidden||reduced)return;raf=requestAnimationFrame(animate);if(t-last<(low?48:32))return;last=t
      shader.uniforms.uTime.value=t*.001;group.rotation.y=t*.00009;group.rotation.x=Math.sin(t*.00025)*.14;particles.rotation.z=t*.000025;rings.forEach((r,i)=>{r.rotation.z=-.55+i*.8+t*.000025*(i?-1:1)});camera.position.x+=(tx*.45-camera.position.x)*.04;camera.position.y+=(-ty*.45-camera.position.y)*.04;camera.lookAt(0,0,0)
      renderer.render(scene,camera)
    }
    const schedule=()=>{if(raf){cancelAnimationFrame(raf);raf=0}if(visible&&!document.hidden&&!reduced)raf=requestAnimationFrame(animate)}
    const io=new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;schedule()});io.observe(el)
    document.addEventListener('visibilitychange',schedule)
    const lost=(e:Event)=>{e.preventDefault();setFallback(true);visible=false;schedule()};renderer.domElement.addEventListener('webglcontextlost',lost)
    return()=>{disposed=true;cancelAnimationFrame(raf);io.disconnect();document.removeEventListener('visibilitychange',schedule);renderer.domElement.removeEventListener('webglcontextlost',lost);ro.disconnect();el.removeEventListener('pointermove',pointer);el.removeEventListener('pointerleave',leave);scene.traverse(obj=>{const m=obj as THREE.Mesh;if(m.geometry)m.geometry.dispose();if(m.material){const mats=Array.isArray(m.material)?m.material:[m.material];mats.forEach(x=>x.dispose())}});renderer.dispose();renderer.domElement.remove()}
  },[compact])
  return <div className={'core-shell '+(compact?'compact':'')}><div className="core-grid"/><div ref={host} className="core-canvas" aria-hidden="true"/>{fallback&&<div className="fallback-orb" aria-hidden="true"/>}<div className="core-label"><span className="pulse"/> JARVIS CORE <b>·</b> SANDBOX</div></div>
}
