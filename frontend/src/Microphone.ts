// Record bounded mono audio for the authenticated JARVIS backend; no files saved.
export type Capture={finish:(submit:boolean)=>void}
export async function captureMicrophone(onDone:(wav:Blob|null)=>void,onError:(message:string)=>void,isCancelled:()=>boolean,onLevel:(level:number)=>void=()=>{}):Promise<Capture>{
 const Audio=window.AudioContext||(window as Window&{webkitAudioContext?:typeof AudioContext}).webkitAudioContext
 if(!Audio||!navigator.mediaDevices?.getUserMedia)throw new Error('Microphone capture requires a supported browser and HTTPS.')
 const context=new Audio()
 try{await context.resume()}catch{await context.close();throw new Error('Audio input could not start.')}
 let stream:MediaStream
 try{stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}})}catch(e){await context.close();throw e}
 if(isCancelled()){stream.getTracks().forEach(t=>t.stop());await context.close();return {finish:()=>{}}}
 const source=context.createMediaStreamSource(stream)
 // ScriptProcessor is used for compatibility with Safari and Chromium without additional worker assets.
 const node=context.createScriptProcessor(2048,1,1),mute=context.createGain();mute.gain.value=0
 const parts:Float32Array[]=[];let size=0,done=false,timer=0,lastLevel=0
 const finish=(submit:boolean)=>{
  if(done)return;done=true;onLevel(0);clearTimeout(timer);node.onaudioprocess=null;source.disconnect();node.disconnect();mute.disconnect();stream.getTracks().forEach(t=>t.stop());void context.close()
  if(!submit||size===0){onDone(null);return}
  try{onDone(wav(parts,size,context.sampleRate))}catch{onError('Could not prepare recorded audio.')}
 }
 node.onaudioprocess=e=>{
  const samples=e.inputBuffer.getChannelData(0)
  if(performance.now()-lastLevel>100){let sum=0;for(let i=0;i<samples.length;i+=4)sum+=samples[i]*samples[i];onLevel(Math.min(1,Math.sqrt(sum/(samples.length/4))*5));lastLevel=performance.now()}
  const remaining=Math.floor(context.sampleRate*8)-size
  if(remaining<=0){finish(true);return}
  const part=samples.slice(0,remaining);parts.push(part);size+=part.length
  if(size>=context.sampleRate*8)finish(true)
 }
 source.connect(node);node.connect(mute);mute.connect(context.destination)
 timer=window.setTimeout(()=>finish(true),8000)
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
