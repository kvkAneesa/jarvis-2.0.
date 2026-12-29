import {useState} from 'react'
import {Fingerprint,KeyRound,ArrowUpRight,ShieldCheck} from 'lucide-react'
type Result={verified:boolean;message:string}
async function request<T>(path:string,body?:unknown):Promise<T>{
 const r=await fetch('/api/identity'+path,{signal:AbortSignal.timeout(65000),...(body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})})
 const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Verification request failed.');return data
}
export default function EntryAccess({onEnter}:{onEnter:(verified:boolean)=>void}){
 const [busy,setBusy]=useState(false),[message,setMessage]=useState('')
 async function verify(kind:'register'|'verify'){
  if(busy)return;setBusy(true);setMessage('Connecting to secure device verification…')
  try{
   const {browserSupportsWebAuthn,startRegistration,startAuthentication}=await import('@simplewebauthn/browser')
   if(!browserSupportsWebAuthn())throw Error('This browser does not support passkeys. Use your existing sign-in instead.')
   const {challenge_id,options}=await request<{challenge_id:string;options:any}>('/'+kind+'/options',{})
   setMessage('Complete the device’s fingerprint, face or PIN prompt.')
   const credential=kind==='register'?await startRegistration({optionsJSON:options}):await startAuthentication({optionsJSON:options})
   const result=await request<Result>('/'+kind+'/finish',{challenge_id,credential})
   if(!result.verified)throw Error('Device verification failed.')
   onEnter(true)
  }catch(e){setMessage((e as Error).message||'Verification cancelled. Try again.')}
  finally{setBusy(false)}
 }
 return <div className="entry-access"><div className="entry-label"><Fingerprint size={23}/><div><strong>Verify your device</strong><small>Secure passkey · Face, fingerprint or device PIN</small></div></div><div className="entry-actions"><button className="btn primary" disabled={busy} onClick={()=>verify('verify')}><ShieldCheck size={18}/>{busy?'Verifying…':'Verify & enter'}<ArrowUpRight size={16}/></button><button className="btn" disabled={busy} onClick={()=>verify('register')}><KeyRound size={16}/>Set up passkey</button></div>{message&&<p className="entry-message" role="status">{message}</p>}<p className="entry-note">Your device verifies you locally. JARVIS never receives biometric images or templates. Passkeys supplement your existing account sign-in.</p><button className="entry-alternative" disabled={busy} onClick={()=>onEnter(false)}>Launch Command Center <ArrowUpRight size={15}/></button></div>
}
