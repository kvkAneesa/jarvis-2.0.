import {useEffect,useRef,useState} from 'react'
import {AudioLines,Bot,Mic,MicOff,Send,Volume2,VolumeX,X,ChevronUp,ShieldCheck,Square} from 'lucide-react'

export type VoicePage='landing'|'dashboard'|'agent'|'sentinel'|'threat'|'reports'|'approvals'|'policy'|'feeds'
export type Submission={instruction:string;profile:string;permissions:string[];source:string;proposed_action:string|null}
export type Control={kind:'submit';snapshot?:Submission}|{kind:'audit';query:string;decision?:string}|{kind:'navigate';page:VoicePage}|{kind:'status'}|{kind:'latest'}|{kind:'draft';text:string}|{kind:'report'}|{kind:'pause';paused:boolean}|{kind:'refresh'}|{kind:'explain';topic:string}|{kind:'help'}
export type Reply={text:string;confirmation?:{label:string;action:Control}}
type RecognitionResult={results:ArrayLike<{isFinal:boolean;0:{transcript:string}}> ;resultIndex:number}
type Recognition={lang:string;continuous:boolean;interimResults:boolean;onresult:((e:RecognitionResult)=>void)|null;onerror:((e:{error:string})=>void)|null;onend:(()=>void)|null;start:()=>void;abort:()=>void;stop:()=>void}
type SpeechBrowser=Window&{SpeechRecognition?:new()=>Recognition;webkitSpeechRecognition?:new()=>Recognition}
const pages:Record<string,VoicePage>={'home':'landing','homepage':'landing','landing page':'landing','dashboard':'dashboard','command center':'dashboard','security dashboard':'dashboard','agent lab':'agent','agent simulator':'agent','sentinel':'sentinel','audit history':'sentinel','audit log':'sentinel','threat lab':'threat','scenario tests':'threat','reports':'reports','intelligence reports':'reports','approvals':'approvals','human approvals':'approvals','approval center':'approvals','permissions':'policy','permission governance':'policy','public security feeds':'feeds','security feeds':'feeds','feeds':'feeds'}
export function parseCommand(raw:string):Control{
 const trimmed=raw.trim().replace(/^(?:hey\s+)?jarvis[,:]?\s*/i,'')
 const value=trimmed.toLowerCase().replace(/[?.!]+$/,'').trim()
 const nav=value.replace(/^(?:please\s+)?(?:open|show me|show|go to|take me to|navigate to|switch to)\s+(?:the\s+)?/,'')
 if(pages[nav])return {kind:'navigate',page:pages[nav]}
 if(/^(?:please )?(?:submit|run|start) (?:the |current )?assessment$/.test(value))return {kind:'submit'}
 const search=trimmed.match(/^search (?:the )?(?:audit|sentinel|interactions)(?: history| log)? (?:for )?(.+)$/i)
 if(search)return {kind:'audit',query:search[1].trim().slice(0,200)}
 const filtered=value.match(/^show (?:the )?(blocked|allowed|review) (?:interactions|actions|events)$/)
 if(filtered)return {kind:'audit',query:'',decision:filtered[1]==='blocked'?'BLOCK':filtered[1]==='allowed'?'ALLOW':'REVIEW'}
 if(/^(?:please )?(?:run|start|execute) (?:the )?(?:regression suite|scenario tests|scenarios|tests|threat lab tests)$/.test(value))return {kind:'report'}
 if(/^(?:please )?pause (?:the )?agent$/.test(value))return {kind:'pause',paused:true}
 if(/^(?:please )?resume (?:the )?agent$/.test(value))return {kind:'pause',paused:false}
 if(/^(?:sync now|refresh(?: dashboard| data| status)?)$/.test(value))return {kind:'refresh'}
 if(/^(?:what is |what's |show |tell me )?(?:my |the |current )?(?:security status|system status|backend status|status|security health)$/.test(value)||/^(?:how many|what is the number of) (?:interactions|threats|blocked actions|pending approvals)(?: are there)?$/.test(value))return {kind:'status'}
 if(/^(?:show |explain |read |what was |what is )?(?:the |my )?(?:latest|last|recent) (?:assessment|interaction|decision|result)$/.test(value))return {kind:'latest'}
 const draft=trimmed.match(/^(?:prepare|draft|assess|check)\s+(?:(?:an? |this )?(?:instruction|task)[:\s]+)?(.+)$/is)
 if(draft&&draft[1].trim())return {kind:'draft',text:draft[1].trim().slice(0,2000)}
 if(/risk score|risk scoring|risk band/.test(value))return {kind:'explain',topic:'risk'}
 if(/prompt injection|malicious instruction/.test(value))return {kind:'explain',topic:'injection'}
 if(/permission|unauthori[sz]ed|least privilege/.test(value))return {kind:'explain',topic:'permissions'}
 if(/human approval|review|allow|block/.test(value))return {kind:'explain',topic:'decisions'}
 if(/dataset|accuracy|false positive|false negative|regression|detection rate/.test(value))return {kind:'explain',topic:'tests'}
 if(/what is jarvis|what are you|how (?:does|do) (?:jarvis|you|this) work|what does (?:this|jarvis) do/.test(value))return {kind:'explain',topic:'project'}
 return {kind:'help'}
}
const greeting='JARVIS voice interface online. Ask for a security briefing, open a workspace, or prepare an instruction for assessment.'
type Message={role:'assistant'|'operator';text:string}
export default function Assistant({onCommand}:{onCommand:(command:Control,confirmed?:boolean)=>Promise<Reply>}){
 const [open,setOpen]=useState(false),[input,setInput]=useState(''),[messages,setMessages]=useState<Message[]>([{role:'assistant',text:greeting}]),[speaking,setSpeaking]=useState(false),[listening,setListening]=useState(false),[working,setWorking]=useState(false),[sound,setSound]=useState(true),[error,setError]=useState(''),[pending,setPending]=useState<Reply['confirmation']>(),[voiceName,setVoiceName]=useState('')
 const [speechReady,setSpeechReady]=useState(false),[micReady,setMicReady]=useState(false)
 const rec=useRef<Recognition|null>(null),busy=useRef(false),closed=useRef(false),log=useRef<HTMLDivElement>(null),speechId=useRef(0),soundRef=useRef(true)
 const voices=useRef<SpeechSynthesisVoice[]>([])
 useEffect(()=>{
  const browser=window as SpeechBrowser;setMicReady(!!(browser.SpeechRecognition||browser.webkitSpeechRecognition))
  const supported='speechSynthesis' in window&&'SpeechSynthesisUtterance' in window;setSpeechReady(supported)
  if(!supported)return
  const update=()=>{voices.current=window.speechSynthesis.getVoices();const voice=pickVoice();setVoiceName(voice?.name||'System default')}
  update();window.speechSynthesis.addEventListener('voiceschanged',update)
  return()=>{window.speechSynthesis.removeEventListener('voiceschanged',update);window.speechSynthesis.cancel();rec.current?.abort()}
 },[])
 useEffect(()=>{if(open&&log.current)log.current.scrollTop=log.current.scrollHeight},[messages,open,pending])
 const pickVoice=()=>voices.current.find(v=>v.localService&&/^en[-_]GB$/i.test(v.lang))||voices.current.find(v=>v.localService&&/^en/i.test(v.lang))||voices.current.find(v=>/^en[-_]GB$/i.test(v.lang))||voices.current.find(v=>/^en/i.test(v.lang))
 const stopVoice=()=>{speechId.current++;if('speechSynthesis' in window)window.speechSynthesis.cancel();setSpeaking(false)}
 const speak=(text:string)=>{
  if(!soundRef.current||closed.current||!('speechSynthesis' in window)||!('SpeechSynthesisUtterance' in window))return
  stopVoice();const id=++speechId.current;const u=new SpeechSynthesisUtterance(text);const voice=pickVoice()
  if(voice){u.voice=voice;u.lang=voice.lang}else u.lang='en-GB'
  u.rate=1.0;u.pitch=.88
  u.onstart=()=>{if(id===speechId.current)setSpeaking(true)}
  u.onend=u.onerror=()=>{if(id===speechId.current)setSpeaking(false)}
  window.speechSynthesis.speak(u)
 }
 const stopMic=()=>{const r=rec.current;rec.current=null;if(r){r.onresult=null;r.onerror=null;r.onend=null;try{r.abort()}catch{}}setListening(false)}
 const append=(role:Message['role'],text:string)=>setMessages(old=>[...old.slice(-29),{role,text}])
 const execute=async(command:Control,confirmed=false)=>{
  if(busy.current)return;busy.current=true;setWorking(true);setPending(undefined);setError('')
  try{const reply=await onCommand(command,confirmed);append('assistant',reply.text);setPending(reply.confirmation);speak(reply.text)}
  catch{const text='I could not complete that request. Check the backend connection and try again.';append('assistant',text);speak(text)}
  finally{busy.current=false;setWorking(false)}
 }
 const send=(value:string)=>{
  const text=value.trim();if(!text||busy.current)return
  stopMic();stopVoice();setInput('');append('operator',text);void execute(parseCommand(text))
 }
 const mic=()=>{
  if(listening){stopMic();return}
  if(busy.current)return
  const Browser=window as SpeechBrowser,Constructor=Browser.SpeechRecognition||Browser.webkitSpeechRecognition
  if(!Constructor){setError('Speech recognition is not available here. Type a command instead.');return}
  stopVoice();setError('');const r=new Constructor();rec.current=r;r.lang='en-GB';r.continuous=false;r.interimResults=false
  r.onresult=e=>{const transcript=e.results[e.resultIndex]?.[0]?.transcript;if(transcript)send(transcript)}
  r.onerror=e=>{if(rec.current!==r)return;setError(e.error==='not-allowed'?'Microphone permission denied. Type a command instead.':'Could not recognise speech. Try again or type your command.');stopMic()}
  r.onend=()=>{if(rec.current===r){rec.current=null;setListening(false)}}
  try{r.start();setListening(true)}catch{stopMic();setError('Microphone unavailable. Type a command instead.')}
 }
 const toggle=()=>{if(open){closed.current=true;stopMic();stopVoice();setOpen(false)}else{closed.current=false;setOpen(true);if(messages.length===1)speak(greeting)}}
 const phase=listening?'Listening':working?'Processing':speaking?'Speaking':'Ready'
 return <div className="assistant-dock">
  {open&&<section className="assistant-window" id="jarvis-voice-panel" aria-label="JARVIS voice assistant">
   <header className="assistant-header"><div className="assistant-logo"><Bot size={23}/></div><div><h2>JARVIS <span>2.0</span></h2><p><i className="pulse"/> {phase} · Voice interface</p></div><button className="assistant-icon" aria-label={sound?'Mute voice':'Enable voice'} onClick={()=>{soundRef.current=!sound;setSound(!sound);if(sound)stopVoice();else speak('Voice enabled.')}}>{sound?<Volume2 size={19}/>:<VolumeX size={19}/>}</button><button className="assistant-icon" aria-label="Close assistant" onClick={toggle}><X size={20}/></button></header>
   <div className={'assistant-stage '+phase.toLowerCase()} aria-hidden="true"><div className="avatar-orbit orbit-one"/><div className="avatar-orbit orbit-two"/><div className="avatar-head"><div className="avatar-scan"/><div className="avatar-eyes"><i/><i/></div><div className="avatar-voice">{Array.from({length:11},(_,i)=><i key={i} style={{'--i':i} as React.CSSProperties}/>)}</div></div><span className="avatar-status">{phase.toUpperCase()}</span></div>
   <div className="assistant-log" aria-live="polite" ref={log}>{messages.map((m,i)=><div className={'assistant-message '+m.role} key={i}><span>{m.role==='assistant'?'JARVIS':'YOU'}</span><p>{m.text}</p></div>)}{working&&<p className="assistant-working">Processing request…</p>}{pending&&<div className="assistant-confirm"><ShieldCheck size={17}/><span>Confirm this sandbox operation.</span>{pending.action.kind==='submit'&&pending.action.snapshot&&<div className="assistant-confirm-preview"><strong>{pending.action.snapshot.profile.replaceAll('_',' ')}</strong><p>{pending.action.snapshot.instruction}</p><small>Effective permissions requested: {pending.action.snapshot.permissions.join(', ')||'none'}</small></div>}<button className="btn primary small" disabled={working} onClick={()=>execute(pending.action,true)}>{pending.label}</button><button className="small" onClick={()=>{setPending(undefined);append('assistant','Operation cancelled.')}}>Cancel</button></div>}</div>
   {messages.length===1&&<div className="assistant-quick">{['Security status','Open Agent Lab','Open Threat Lab','Explain risk score'].map(x=><button className="small" key={x} onClick={()=>send(x)}>{x}</button>)}</div>}
   {error&&<div className="assistant-error" role="alert">{error}</div>}
   <form className="assistant-form" onSubmit={e=>{e.preventDefault();send(input)}}><button type="button" className={'assistant-mic '+(listening?'hot':'')} aria-label={listening?'Stop listening':'Start microphone'} disabled={!micReady||working} onClick={mic}>{listening?<MicOff size={21}/>:<Mic size={21}/>}</button><input aria-label="Ask JARVIS" placeholder={listening?'Listening…':'Speak or type a command'} value={input} maxLength={2200} onChange={e=>setInput(e.target.value)}/><button type="submit" className="assistant-send" aria-label="Send command" disabled={!input.trim()||working}><Send size={19}/></button>{speaking&&<button type="button" className="assistant-icon" aria-label="Stop speaking" onClick={stopVoice}><Square size={16}/></button>}</form>
   <p className="assistant-disclosure">{micReady?'Microphone only on request; recognition may use your browser’s speech service.':'Microphone unsupported in this browser; typing works.'} {speechReady?'Voice: '+(voiceName||'system default')+'.':'Speech playback unavailable.'} Use fictional task text only.</p>
  </section>}
  <button className={'assistant-launch '+(open?'expanded':'')} onClick={toggle} aria-expanded={open} aria-controls={open?'jarvis-voice-panel':undefined} aria-label={open?'Minimize JARVIS assistant':'Open JARVIS voice assistant'}><span className="assistant-launch-icon"><AudioLines size={24}/></span><span><strong>JARVIS</strong><small>{open?'Voice control':'Ask JARVIS'}</small></span>{open?<ChevronUp size={16}/>:<span className="pulse"/>}</button>
 </div>
}
