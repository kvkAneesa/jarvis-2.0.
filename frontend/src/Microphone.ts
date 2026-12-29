// Capture user-consented audio. Worklet preferred, legacy processor fallback.
export type Capture={finish:(submit:boolean)=>void}
export async function captureMicrophone(onDone:(wav:Blob|null)=>void,onError:(message:string)=>void,isCancelled:()=>boolean,onLevel:(level:number)=>void=()=>{},onReady:()=>void=()=>{}):Promise<Capture>{
 const Audio=window.AudioContext||(window as Window&{webkitAudioContext?:typeof AudioContext}).webkitAudioContext
 if(!Audio||!navigator.mediaDevices?.getUserMedia)throw new Error('Microphone capture requires a supported browser and HTTPS.')
 const context=new Audio()
 // Start resume in the user gesture without waiting on it before the permission prompt.
 const resume=context.resume().catch(()=>{})
 let stream:MediaStream
 try{stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}})}catch(e){void context.close();throw e}
 if(isCancelled()){stream.getTracks().forEach(t=>t.stop());void context.close();return {finish:()=>{}}}
 try{await Promise.race([resume.then(()=>context.resume()),new Promise((_,reject)=>window.setTimeout(()=>reject(new Error('Audio input could not start.')),5000))])}catch(e){stream.getTracks().forEach(t=>t.stop());void context.close();throw e}
 if(isCancelled()){stream.getTracks().forEach(t=>t.stop());void context.close();return {finish:()=>{}}}
 const source=context.createMediaStreamSource(stream),mute=context.createGain();mute.gain.value=0
 const rate=context.sampleRate,parts:Float32Array[]=[];let size=0,done=false,timer=0,lastLevel=0,heard=false,lastSpeech=0
 let node:AudioWorkletNode|ScriptProcessorNode
 const finish=(submit:boolean)=>{
  if(done)return;done=true;onLevel(0);clearTimeout(timer)
  if("onaudioprocess" in node)node.onaudioprocess=null;else node.port.onmessage=null
  source.disconnect();node.disconnect();mute.disconnect();stream.getTracks().forEach(t=>t.stop());void context.close()
  if(!submit){onDone(null);return}
  if(!heard||size<rate*.15){onError('No clear microphone signal detected. Check the selected input and try again.');onDone(null);return}
  try{onDone(wav(parts,size,rate))}catch{onError('Could not prepare recorded audio.');onDone(null)}
 }
 const samplesReceived=(samples:Float32Array)=>{
  if(done)return
  const remaining=Math.floor(rate*8)-size
  if(remaining<=0){finish(true);return}
  const part=samples.slice(0,remaining);parts.push(part);size+=part.length
  let sum=0;for(let i=0;i<part.length;i+=4)sum+=part[i]*part[i]
  const rms=Math.sqrt(sum/Math.ceil(part.length/4)),elapsed=size/rate
  if(rms>.003){heard=true;lastSpeech=elapsed}
  if(performance.now()-lastLevel>100){onLevel(Math.min(1,rms*7));lastLevel=performance.now()}
  if(size>=rate*8||(heard&&elapsed>1.6&&elapsed-lastSpeech>1.15))finish(true)
 }
 try{
  if(!context.audioWorklet||typeof AudioWorkletNode==='undefined')throw Error('No audio worklet')
  await context.audioWorklet.addModule('/jarvis-mic-worklet.js')
  node=new AudioWorkletNode(context,'jarvis-mic');node.port.onmessage=e=>samplesReceived(e.data as Float32Array)
 }catch{const fallback=context.createScriptProcessor(2048,1,1);fallback.onaudioprocess=e=>samplesReceived(e.inputBuffer.getChannelData(0));node=fallback}
 if(isCancelled()){finish(false);return {finish}}
 source.connect(node);node.connect(mute);mute.connect(context.destination)
 timer=window.setTimeout(()=>finish(true),8500);onReady()
 return {finish}
}
function wav(parts:Float32Array[],size:number,rate:number):Blob{
 const merged=new Float32Array(size);let offset=0;for(const p of parts){merged.set(p,offset);offset+=p.length}
 const outputRate=16000,ratio=rate/outputRate,count=Math.min(160000,Math.floor(size/ratio)),buffer=new ArrayBuffer(44+count*2),view=new DataView(buffer)
 const tag=(pos:number,s:string)=>{for(let i=0;i<s.length;i++)view.setUint8(pos+i,s.charCodeAt(i))}
 tag(0,'RIFF');view.setUint32(4,36+count*2,true);tag(8,'WAVE');tag(12,'fmt ');view.setUint32(16,16,true);view.setUint16(20,1,true);view.setUint16(22,1,true);view.setUint32(24,outputRate,true);view.setUint32(28,outputRate*2,true);view.setUint16(32,2,true);view.setUint16(34,16,true);tag(36,'data');view.setUint32(40,count*2,true)
 for(let i=0;i<count;i++){const start=Math.floor(i*ratio),end=Math.min(size,Math.max(start+1,Math.floor((i+1)*ratio)));let sum=0;for(let j=start;j<end;j++)sum+=merged[j];const x=Math.max(-1,Math.min(1,sum/(end-start)));view.setInt16(44+i*2,x<0?x*32768:x*32767,true)}
 return new Blob([buffer],{type:'audio/wav'})
}
