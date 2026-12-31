// CW-avain äänisäikeessä. Puhelimen selain pysäyttää sivun ajastimet noin 0,2 s:ksi jokaisen kosketuksen
// jälkeen; täällä ajoitus ja sivuääni kulkevat näytteen tarkkuudella siitä riippumatta.
registerProcessor("cwkey",class extends AudioWorkletProcessor{
  constructor(){super();this.on=0;this.env=0;this.ph=0;this.due=null;this.f=null;this.now=null;this.dot=60;const p=this.port;
    this.key=globalThis.Cw.make({dot:()=>this.dot,send:c=>p.postMessage({send:c}),tone:on=>{this.on=on?1:0;p.postMessage({tone:this.on,at:(this.now===null?currentFrame:this.now)*1000/sampleRate})},
      set:(f,ms)=>{this.f=f;this.due=(this.now===null?currentFrame:this.now)+ms*sampleRate/1000},clear:()=>{this.f=null},now:()=>(this.now===null?currentFrame:this.now)*1000/sampleRate});
    p.onmessage=({data:m})=>{if(m.dot)this.dot=m.dot;if(m.bug!==undefined)this.key.bug(m.bug);if(m.stop)this.key.stop();else if(m.k==="1")this.key.straight(m.on,m.when);else if(m.k){p.postMessage({at:currentFrame*1000/sampleRate,mk:m.k+(m.on?"v":"^")});this.key.paddle(m.k,m.on)}}}
  process(_,out){const o=out[0][0],a=1-Math.exp(-1/(.003*sampleRate)),w=2*Math.PI*600/sampleRate;
    for(let i=0;i<o.length;i++){
      while(this.f&&currentFrame+i>=this.due){const f=this.f;this.f=null;this.now=this.due;f();this.now=null}
      this.env+=(this.on-this.env)*a;this.ph=(this.ph+w)%(2*Math.PI);o[i]=Math.sin(this.ph)*this.env*.25}
    return true}});
