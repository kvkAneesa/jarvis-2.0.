import {useEffect,useRef,useState} from 'react'
import {captureMicrophone,type Capture} from './Microphone'
import {AudioLines,Bot,Mic,MicOff,Send,Volume2,VolumeX,X,ChevronUp,ShieldCheck,Square} from 'lucide-react'

export type VoicePage='landing'|'dashboard'|'agent'|'sentinel'|'threat'|'reports'|'approvals'|'policy'|'feeds'|'bioshield'|'deviceshield'|'otpshield'
export type Submission={instruction:string;profile:string;permissions:string[];source:string;proposed_action:string|null}
export type Control={kind:'submit';snapshot?:Submission}|{kind:'audit';query:string;decision?:string}|{kind:'navigate';page:VoicePage}|{kind:'status'}|{kind:'latest'}|{kind:'draft';text:string}|{kind:'report'}|{kind:'pause';paused:boolean}|{kind:'refresh'}|{kind:'explain';topic:string}|{kind:'help'}
export type Reply={text:string;confirmation?:{label:string;action:Control}}
type RecognitionResult={results:ArrayLike<{isFinal:boolean;0:{transcript:string}}> ;resultIndex:number}
type Recognition={lang:string;continuous:boolean;interimResults:boolean;onresult:((e:RecognitionResult)=>void)|null;onerror:((e:{error:string})=>void)|null;onend:(()=>void)|null;start:()=>void;abort:()=>void;stop:()=>void}
type SpeechBrowser=Window&{SpeechRecognition?:new()=>Recognition;webkitSpeechRecognition?:new()=>Recognition}
const greeting='JARVIS voice interface online. Ask for a security briefing, open a workspace, or prepare an instruction for assessment.'
type Message={role:'assistant'|'operator';text:string}
export default function Assistant({onCommand}:{onCommand:(command:Control,confirmed?:boolean)=>Promise<Reply>}){
 const [open,setOpen]=useState(false),[input,setInput]=useState(''),[messages,setMessages]=useState<Message[]>([{role:'assistant',text:greeting}]),[speaking,setSpeaking]=useState(false),[listening,setListening]=useState(false),[working,setWorking]=useState(false),[sound,setSound]=useState(true),[error,setError]=useState(''),[pending,setPending]=useState<Reply['confirmation']>(),[voiceName,setVoiceName]=useState('')
 const [speechReady,setSpeechReady]=useState(false),[micReady,setMicReady]=useState(false),[serverAvailable,setServerAvailable]=useState(false),[mode,setMode]=useState<'browser'|'server'>('browser'),[backendReady,setBackendReady]=useState(false),[captureReady,setCaptureReady]=useState(false)
 const rec=useRef<Recognition|null>(null),busy=useRef(false),closed=useRef(false),log=useRef<HTMLDivElement>(null),speechId=useRef(0),soundRef=useRef(true)
 const capture=useRef<Capture|null>(null),captureVersion=useRef(0),capChecked=useRef(false),capPending=useRef(false),modeSelected=useRef(false),browserHeard=useRef(false)
 const voices=useRef<SpeechSynthesisVoice[]>([]),selectedVoice=useRef('')
 const [micLevel,setMicLevel]=useState(0),[micConnecting,setMicConnecting]=useState(false),[capLoading,setCapLoading]=useState(false),[transcriptPreview,setTranscriptPreview]=useState('')
 const [voiceOptions,setVoiceOptions]=useState<SpeechSynthesisVoice[]>([]),[voiceChoice,setVoiceChoice]=useState(''),[aiConfigured,setAiConfigured]=useState(false),[aiStatus,setAiStatus]=useState('not_checked'),[allowAI,setAllowAI]=useState(false),[answerMode,setAnswerMode]=useState('Local knowledge')
 useEffect(()=>{
  const browser=window as SpeechBrowser;setMicReady(!!(browser.SpeechRecognition||browser.webkitSpeechRecognition));setCaptureReady(!!navigator.mediaDevices?.getUserMedia&&!!(window.AudioContext||(window as Window&{webkitAudioContext?:typeof AudioContext}).webkitAudioContext))
  const supported='speechSynthesis' in window&&'SpeechSynthesisUtterance' in window;setSpeechReady(supported)
  if(!supported)return
  const update=()=>{voices.current=window.speechSynthesis.getVoices();setVoiceOptions(voices.current.filter(v=>/^en/i.test(v.lang)));const voice=pickVoice();setVoiceName(voice?.name||'System default')}
  update();window.speechSynthesis.addEventListener('voiceschanged',update)
  return()=>{window.speechSynthesis.removeEventListener('voiceschanged',update);window.speechSynthesis.cancel();rec.current?.abort();captureVersion.current++;capture.current?.finish(false)}
 },[])
 useEffect(()=>{if(open&&log.current)log.current.scrollTop=log.current.scrollHeight},[messages,open,pending])
 const pickVoice=()=>voices.current.find(v=>v.voiceURI===selectedVoice.current)||voices.current.find(v=>v.localService&&/^en/i.test(v.lang)&&/Samantha|Karen|Serena|Moira|Tessa|Ava|Allison/i.test(v.name))||voices.current.find(v=>v.localService&&/^en[-_]GB$/i.test(v.lang))||voices.current.find(v=>v.localService&&/^en/i.test(v.lang))||voices.current.find(v=>/^en[-_]GB$/i.test(v.lang))||voices.current.find(v=>/^en/i.test(v.lang))
 const stopVoice=()=>{speechId.current++;if('speechSynthesis' in window)window.speechSynthesis.cancel();setSpeaking(false)}
 const speak=(text:string)=>{
  if(!soundRef.current||closed.current||!('speechSynthesis' in window)||!('SpeechSynthesisUtterance' in window))return
  stopVoice();const id=++speechId.current;const u=new SpeechSynthesisUtterance(text);const voice=pickVoice()
  if(voice){u.voice=voice;u.lang=voice.lang}else u.lang='en-GB'
  u.rate=.98;u.pitch=1.02
  u.onstart=()=>{if(id===speechId.current)setSpeaking(true)}
  u.onend=u.onerror=()=>{if(id===speechId.current)setSpeaking(false)}
  window.speechSynthesis.speak(u)
 }
 const stopMic=()=>{captureVersion.current++;const current=capture.current;capture.current=null;current?.finish(false);const r=rec.current;rec.current=null;if(r){r.onresult=null;r.onerror=null;r.onend=null;try{r.abort()}catch{}}setListening(false);setMicConnecting(false);setMicLevel(0)}
 const append=(role:Message['role'],text:string)=>setMessages(old=>[...old.slice(-29),{role,text}])
 const execute=async(command:Control,confirmed=false)=>{
  if(busy.current)return;busy.current=true;setWorking(true);setPending(undefined);setError('')
  try{const reply=await onCommand(command,confirmed);append('assistant',reply.text);setPending(reply.confirmation);speak(reply.text)}
  catch{const text='I could not complete that request. Check the backend connection and try again.';append('assistant',text);speak(text)}
  finally{busy.current=false;setWorking(false)}
 }
 const send=async(value:string,source:'microphone'|'typed'='typed')=>{
  const text=value.trim();if(!text||busy.current)return
  stopMic();stopVoice();setInput('');setPending(undefined);setError('');append('operator',text)
  busy.current=true;setWorking(true)
  try{
   const r=await fetch('/api/assistant/command',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({transcript:text,source,allow_ai:allowAI}),signal:AbortSignal.timeout(65000)})
   if(!r.ok)throw new Error('Backend command request failed ('+r.status+').')
   const data=await r.json() as {command:Control;reply:string|null;mode?:string};setBackendReady(true);setAnswerMode(data.mode==='ai'?'AI API':data.mode==='out_of_scope'?'Out of scope':data.mode==='local_fallback'?'Local fallback':data.mode==='local'?'Local knowledge':'Website control')
   const reply=data.reply===null?await onCommand(data.command):{text:data.reply}
   append('assistant',reply.text);setPending(reply.confirmation);speak(reply.text)
  }catch(e){setBackendReady(false);setError((e as Error).message);append('assistant','The backend could not process the command. Try again once the connection is restored.')}
  finally{busy.current=false;setWorking(false)}
 }
 const transcribe=async(wav:Blob)=>{
  if(closed.current||busy.current)return
  busy.current=true;setWorking(true)
  let transcript=''
  try{
   const r=await fetch('/api/assistant/transcribe',{method:'POST',headers:{'Content-Type':'audio/wav'},body:wav,signal:AbortSignal.timeout(65000)})
   if(!r.ok){let detail='Server could not recognise audio.';try{detail=(await r.json()).detail||detail}catch{}throw new Error(detail)}
   const data=await r.json() as {transcript:string};if(!data.transcript.trim()){setError('No speech detected. Try a short, clear English command.');return}
   transcript=data.transcript;setTranscriptPreview(transcript)
  }catch(e){setError((e as Error).message+' Switch to Browser speech or type if needed.')}
  finally{busy.current=false;setWorking(false)}
  if(transcript&&!closed.current)void send(transcript,'microphone')
 }
 const mic=async()=>{
  if(listening){if(capture.current){const active=capture.current;capture.current=null;setListening(false);active.finish(true)}else if(rec.current){try{rec.current.stop()}catch{stopMic()}}else stopMic();return}
  if(busy.current)return
  modeSelected.current=true;stopVoice();setError('');setTranscriptPreview('')
  if(mode==='server'&&serverAvailable&&captureReady){
   const version=++captureVersion.current;setListening(true);setMicConnecting(true)
   try{
    const recording=await captureMicrophone(wav=>{if(version!==captureVersion.current)return;capture.current=null;setListening(false);setMicConnecting(false);if(wav)void transcribe(wav)},message=>{setListening(false);setMicConnecting(false);setError(message)},()=>version!==captureVersion.current||closed.current,setMicLevel,()=>setMicConnecting(false))
    if(version===captureVersion.current)capture.current=recording;else recording.finish(false)
   }catch{if(version===captureVersion.current){setListening(false);setMicConnecting(false);setError('Microphone could not start. Allow microphone access in browser site settings, or try Browser speech.')}}return
  }
  const Browser=window as SpeechBrowser,Constructor=Browser.SpeechRecognition||Browser.webkitSpeechRecognition
  if(!Constructor){setError('Browser speech recognition unavailable. Select server microphone or type a command.');return}
  const r=new Constructor();rec.current=r;browserHeard.current=false;r.lang='en-IN';r.continuous=false;r.interimResults=true
  r.onresult=e=>{const result=e.results[e.resultIndex];if(!result)return;const transcript=result[0]?.transcript;if(transcript){if(result.isFinal){browserHeard.current=true;setTranscriptPreview(transcript);void send(transcript,'microphone')}else setInput(transcript)}}
  r.onerror=e=>{if(rec.current!==r)return;setError(e.error==='not-allowed'?'Microphone permission denied. Allow microphone access in your browser site settings.':e.error==='network'?'Browser speech service unavailable. Try server microphone or type.':'No speech recognised. Try again or type your command.');stopMic()}
  r.onend=()=>{if(rec.current===r){rec.current=null;setListening(false);if(!browserHeard.current)setError('No final speech received. Try again, or send the text shown in the input.')}}
  try{r.start();setListening(true)}catch{stopMic();setError('Microphone unavailable. Type a command instead.')}
 }
 const checkCapabilities=async()=>{if(capPending.current)return;capPending.current=true;setCapLoading(true)
  try{const r=await fetch('/api/assistant/capabilities',{signal:AbortSignal.timeout(65000)});if(!r.ok)throw Error('Assistant backend unavailable ('+r.status+')');const c=await r.json();capChecked.current=true;setBackendReady(!!c.command_backend);setServerAvailable(!!c.server_transcription_configured);setAiConfigured(!!c.chat_api_configured);setAiStatus(c.chat_api_status||'not_checked');if(!modeSelected.current&&c.server_transcription_configured&&typeof navigator.mediaDevices?.getUserMedia==='function')setMode('server')}
  catch(e){setBackendReady(false);setError((e as Error).message+'. Retry connection, or use browser speech if available.')}
  finally{capPending.current=false;setCapLoading(false)}
 }
 const toggle=()=>{if(open){closed.current=true;stopMic();stopVoice();setOpen(false)}else{closed.current=false;setOpen(true);if(messages.length===1)speak(greeting);if(!capChecked.current)void checkCapabilities()}}

 const phase=micConnecting?'Connecting microphone':listening?'Listening':working?'Processing':speaking?'Speaking':'Ready'
 return <div className="assistant-dock">
  {open&&<section className="assistant-window" id="jarvis-voice-panel" aria-label="JARVIS voice assistant">
   <header className="assistant-header"><div className="assistant-logo"><Bot size={23}/></div><div><h2>JARVIS <span>2.0</span></h2><p><i className="pulse"/> {phase} · {backendReady?'Backend connected':'Backend unverified'}</p></div><button className="assistant-icon" aria-label={sound?'Mute voice':'Enable voice'} onClick={()=>{soundRef.current=!sound;setSound(!sound);if(sound)stopVoice();else speak('Voice enabled.')}}>{sound?<Volume2 size={19}/>:<VolumeX size={19}/>}</button><button className="assistant-icon" aria-label="Close assistant" onClick={toggle}><X size={20}/></button></header>
   <div className={'assistant-stage '+phase.toLowerCase()} aria-hidden="true"><div className="avatar-orbit orbit-one"/><div className="avatar-orbit orbit-two"/><div className="avatar-head"><div className="avatar-scan"/><div className="avatar-eyes"><i/><i/></div><div className="avatar-voice">{Array.from({length:11},(_,i)=><i key={i} style={{'--i':i} as React.CSSProperties}/>)}</div></div><span className="avatar-status">{phase.toUpperCase()}</span></div>
   <div className="assistant-log" aria-live="polite" ref={log}>{messages.map((m,i)=><div className={'assistant-message '+m.role} key={i}><span>{m.role==='assistant'?'JARVIS':'YOU'}</span><p>{m.text}</p></div>)}{working&&<p className="assistant-working">Processing request…</p>}{pending&&<div className="assistant-confirm"><ShieldCheck size={17}/><span>Confirm this sandbox operation.</span>{pending.action.kind==='submit'&&pending.action.snapshot&&<div className="assistant-confirm-preview"><strong>{pending.action.snapshot.profile.replaceAll('_',' ')}</strong><p>{pending.action.snapshot.instruction}</p><small>Effective permissions requested: {pending.action.snapshot.permissions.join(', ')||'none'}</small></div>}<button className="btn primary small" disabled={working} onClick={()=>execute(pending.action,true)}>{pending.label}</button><button className="small" onClick={()=>{setPending(undefined);append('assistant','Operation cancelled.')}}>Cancel</button></div>}</div>
   {messages.length===1&&<div className="assistant-quick">{['Security status','Open Agent Lab','Open Threat Lab','Explain risk score'].map(x=><button className="small" key={x} onClick={()=>send(x)}>{x}</button>)}</div>}
   {error&&<div className="assistant-error" role="alert">{error}</div>}<div className="mic-action-row"><button className={'btn primary '+(listening?'hot':'')} onClick={mic} disabled={working||!(mode==='server'?serverAvailable&&captureReady:micReady)}>{listening?<MicOff size={19}/>:<Mic size={19}/>} {micConnecting?'Cancel microphone request':listening?'Stop & send':'Start listening'}</button><button className="btn small" disabled={capLoading||listening||working} onClick={checkCapabilities}>{capLoading?'Connecting…':'Retry connection'}</button></div>{transcriptPreview&&<p className="assistant-disclosure">Heard: {transcriptPreview}</p>}<div className="voice-mode"><label htmlFor="voice-mode">Microphone engine</label><select id="voice-mode" value={mode} disabled={listening||working} onChange={e=>{modeSelected.current=true;setMode(e.target.value as 'browser'|'server')}}><option value="server" disabled={!serverAvailable||!captureReady}>Server microphone {serverAvailable?'':'(unavailable)'}</option><option value="browser" disabled={!micReady}>Browser speech {micReady?'':'(unavailable)'}</option></select></div>
   <div className="voice-mode"><label htmlFor="voice-choice">Reply voice</label><select id="voice-choice" value={voiceChoice} disabled={!speechReady} onChange={e=>{selectedVoice.current=e.target.value;setVoiceChoice(e.target.value);setVoiceName(pickVoice()?.name||'System default')}}><option value="">Natural English (automatic)</option>{voiceOptions.map(v=><option key={v.voiceURI} value={v.voiceURI}>{v.name} · {v.lang}</option>)}</select><button className="small" onClick={()=>speak('JARVIS voice interface ready.')} disabled={!speechReady}>Test</button></div><div className="voice-mode"><label><input type="checkbox" checked={allowAI} disabled={!aiConfigured} onChange={e=>setAllowAI(e.target.checked)}/> AI answers {aiConfigured?'(sends question text to provider)':'(API key not configured)'}</label><small title={aiStatus.replaceAll('_',' ')}>{answerMode}</small></div>{aiConfigured&&<p className="assistant-disclosure">OpenAI: {aiStatus==='model_access_verified'?'model access verified':aiStatus.replaceAll('_',' ')}. Generation availability is confirmed only after an AI reply.</p>}
   {listening&&mode==='server'&&<div className="mic-meter" role="meter" aria-label="Microphone signal level" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(micLevel*100)}><span style={{width:(micLevel*100)+'%'}}/></div>}
   <form className="assistant-form" onSubmit={e=>{e.preventDefault();send(input)}}><button type="button" className={'assistant-mic '+(listening?'hot':'')} aria-label={listening?'Stop listening':'Start microphone'} title={listening?'Stop and send':'Start microphone'} disabled={working||!(mode==='server'?serverAvailable&&captureReady:micReady)} onClick={mic}>{listening?<MicOff size={21}/>:<Mic size={21}/>}</button><input aria-label="Ask JARVIS" placeholder={listening?(mode==='server'?'Recording — tap mic to send':'Listening…'):'Speak or type a command'} value={input} maxLength={2200} onChange={e=>setInput(e.target.value)}/><button type="submit" className="assistant-send" aria-label="Send command" disabled={!input.trim()||working}><Send size={19}/></button>{speaking&&<button type="button" className="assistant-icon" aria-label="Stop speaking" onClick={stopVoice}><Square size={16}/></button>}</form>
   <p className="assistant-disclosure">{mode==='server'?'Tap Start listening, speak clearly, then pause or tap Stop & send. Records up to 8 seconds; raw audio is not retained.':'Browser speech uses your browser’s speech service; recognised text is sent to the JARVIS backend.'} {speechReady?'Voice: '+(voiceName||'system default')+'.':'Speech playback unavailable.'} Use fictional task text only.</p>
  </section>}
  <button className={'assistant-launch '+(open?'expanded':'')} onClick={toggle} aria-expanded={open} aria-controls={open?'jarvis-voice-panel':undefined} aria-label={open?'Minimize JARVIS assistant':'Open JARVIS voice assistant'}><span className="assistant-launch-icon"><AudioLines size={24}/></span><span><strong>JARVIS</strong><small>{open?'Voice control':'Ask JARVIS'}</small></span>{open?<ChevronUp size={16}/>:<span className="pulse"/>}</button>
 </div>
}
