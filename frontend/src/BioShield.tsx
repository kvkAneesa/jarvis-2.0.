import {useEffect,useRef,useState} from 'react'
import {Camera,Fingerprint,ShieldCheck,ScanFace,KeyRound} from 'lucide-react'
import {startRegistration,startAuthentication,browserSupportsWebAuthn} from '@simplewebauthn/browser'
import type {Detection,FaceDetection} from '@mediapipe/face_detection'
type Device={id:string;created_at:number;last_verified?:number}
async function request(path:string,body?:unknown){
 const res=await fetch('/api/identity'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
 const data=await res.json();if(!res.ok)throw Error(data.detail||'Device service unavailable');return data
}
export default function BioShield(){
 const video=useRef<HTMLVideoElement>(null),session=useRef(0),stream=useRef<MediaStream|null>(null)
 const [camera,setCamera]=useState(false),[phase,setPhase]=useState('Camera off'),[faces,setFaces]=useState<Detection[]>([]),[ratio,setRatio]=useState(4/3),[devices,setDevices]=useState<Device[]>([]),[message,setMessage]=useState(''),[busy,setBusy]=useState(false)
 const stop=()=>{session.current++;stream.current?.getTracks().forEach(t=>t.stop());stream.current=null;if(video.current)video.current.srcObject=null;setCamera(false);setFaces([]);setPhase('Camera off')}
 useEffect(()=>{void request('/devices').then(setDevices).catch(e=>setMessage(e.message));return()=>{session.current++;stream.current?.getTracks().forEach(t=>t.stop())}},[])
 const start=async()=>{
  if(!navigator.mediaDevices?.getUserMedia){setPhase('Camera requires a secure browser');return}
  const id=++session.current;setCamera(true);setPhase('Requesting camera access');let detector:FaceDetection|undefined
  try{
   const media=await navigator.mediaDevices.getUserMedia({video:{facingMode:'user',width:{ideal:640},height:{ideal:480}},audio:false})
   if(session.current!==id){media.getTracks().forEach(t=>t.stop());return}
   stream.current=media;const v=video.current;if(!v)throw Error('Camera preview unavailable')
   v.srcObject=media;await v.play();setRatio(v.videoWidth/v.videoHeight||4/3);setPhase('Loading face-position model')
   const module=await import('@mediapipe/face_detection')
   if(session.current!==id)return
   detector=new module.FaceDetection({locateFile:file=>'/face-model/'+file});detector.setOptions({model:'short',minDetectionConfidence:.65,selfieMode:false})
   detector.onResults(result=>{if(session.current!==id)return;setFaces(result.detections);setPhase(result.detections.length===1?'Face located · position only':result.detections.length>1?'Only one face in frame, please':'Align your face in the center')})
   while(session.current===id){if(v.readyState>=2)await detector.send({image:v});await new Promise(r=>setTimeout(r,180))}
  }catch(e){if(session.current===id){stop();setPhase('Camera/model unavailable: '+(e instanceof Error?e.message:'permission denied'))}}
  finally{if(detector)await detector.close().catch(()=>{})}
 }
 const ceremony=async(kind:'register'|'verify')=>{
  if(!browserSupportsWebAuthn()){setMessage('Passkeys are not supported in this browser.');return}
  setBusy(true);setMessage('')
  try{const {challenge_id,options}=await request('/'+kind+'/options',{});const credential=kind==='register'?await startRegistration({optionsJSON:options}):await startAuthentication({optionsJSON:options});const result=await request('/'+kind+'/finish',{challenge_id,credential});setMessage(result.message);setDevices(await request('/devices'))}
  catch(e){setMessage(e instanceof Error?e.message:'Device verification cancelled.')}
  finally{setBusy(false)}
 }
 const revoke=async(id:string)=>{if(!confirm('Remove this sandbox passkey?'))return;setBusy(true);try{await request('/revoke',{id});setDevices(await request('/devices'));setMessage('Passkey removed from JARVIS.')}catch(e){setMessage((e as Error).message)}finally{setBusy(false)}}
 return <><div className="page-head"><div><div className="eyebrow">DEVICE SECURITY</div><h1>BioShield</h1><p>On-device face positioning and cryptographic passkey verification.</p></div></div><div className="bio-grid"><section className="bio-panel"><div className="bio-title"><ScanFace/><h2>Camera face scanner</h2></div><p>Detect face position locally. No camera frames are sent or saved, and this scanner does not identify you.</p><div className="bio-view" style={{aspectRatio:ratio}}><video ref={video} autoPlay muted playsInline style={{visibility:camera?'visible':'hidden'}}/><div className="bio-oval"/>{camera&&<div className="bio-sweep"/>}<svg className="bio-overlay" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">{faces.map((face,i)=>{const b=face.boundingBox;return <g key={i} stroke="#00e5ff" strokeWidth=".5" fill="none"><rect x={(1-b.xCenter-b.width/2)*100} y={(b.yCenter-b.height/2)*100} width={b.width*100} height={b.height*100} strokeDasharray="1.3 1.1"/>{face.landmarks.map((p,j)=><circle key={j} cx={(1-p.x)*100} cy={p.y*100} r=".9" fill="#00e5ff"/>)}</g>})}</svg>{!camera&&<Camera size={45} className="bio-placeholder"/>}</div><div className="bio-status" role="status"><span className={camera?'pulse':''}/>{phase}</div><button className="btn primary" onClick={camera?stop:start}><Camera size={18}/>{camera?'Stop camera':'Start camera'}</button></section><section className="bio-panel"><div className="bio-title"><Fingerprint/><h2>Device passkeys</h2></div><p>Use your device's supported verification method: fingerprint, face or PIN. The browser and operating system handle it securely. JARVIS verifies a signed challenge, not a fingerprint or face image.</p><div className="bio-key"><ShieldCheck size={60}/><span>{devices.length} registered passkey{devices.length!==1?'s':''}</span></div><div className="bio-actions"><button className="btn primary" disabled={busy} onClick={()=>ceremony('register')}><KeyRound size={17}/>Register passkey</button><button className="btn" disabled={busy||!devices.length} onClick={()=>ceremony('verify')}>Verify device</button></div>{message&&<p role="status" className="bio-status">{message}</p>}{devices.map((d,i)=><div className="bio-device" key={d.id}><div>Passkey {i+1}<small>{d.last_verified?'Last verified '+new Date(d.last_verified*1000).toLocaleString():'Registered '+new Date(d.created_at*1000).toLocaleDateString()}</small></div><button className="small" disabled={busy} onClick={()=>revoke(d.id)}>Remove</button></div>)}<small>Sandbox demonstration only. Passkeys supplement the existing shared account; they do not replace login.</small></section></div></>
}
