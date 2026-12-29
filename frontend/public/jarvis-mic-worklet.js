// Process only during an explicitly initiated recording.
class JarvisMic extends AudioWorkletProcessor {
 constructor(){super();this.buf=new Float32Array(2048);this.offset=0}
 process(inputs){const input=inputs[0]?.[0];if(input){for(let i=0;i<input.length;i++){this.buf[this.offset++]=input[i];if(this.offset===this.buf.length){this.port.postMessage(this.buf,[this.buf.buffer]);this.buf=new Float32Array(2048);this.offset=0}}}return true}
}
registerProcessor('jarvis-mic',JarvisMic);
