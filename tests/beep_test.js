// Lähetyksen merkkiääni ei saa kuulua lähetyksessä
const fs=require("fs"),vm=require("vm"),a=require("assert"),src=fs.readFileSync(__dirname+"/../web/beep.js","utf8");
function make(P={},late=.02){const tones=[],timers=[],track={enabled:false},b={classList:{toggle(){}}};let now=0;
  class AC{constructor(){this.state="running";this.outputLatency=late;this.baseLatency=0;this.destination={}}get currentTime(){return now/1000}suspend(){return Promise.resolve()}resume(){return Promise.resolve()}
    createGain(){return{gain:{setValueAtTime(){},linearRampToValueAtTime(){}},connect:x=>x}}
    createOscillator(){const o={frequency:{value:0},connect:x=>x,start:t=>{o.t=t;tones.push(o)},stop:t=>{o.end=t===undefined?Math.min(o.end,now/1000):t}};return o}}
  const c=vm.createContext({P,AudioContext:AC,tx:false,txBad:false,listening:true,st:{},mic:{getAudioTracks:()=>[track]},navigator:{},$:()=>b,T:s=>s,txt(){},toast(){},keep(){},setInterval(){},
    setTimeout:(f,ms)=>timers.push({f,at:now+ms}),clearTimeout:i=>{if(timers[i-1])timers[i-1].f=null}});c.window=c;vm.runInContext("var showTx=()=>{};"+src,c);
  const run=ms=>{const to=now+ms;for(;;){const n=timers.filter(t=>t.f&&t.at<=to).sort((x,y)=>x.at-y.at)[0];if(!n)break;now=n.at;const f=n.f;n.f=null;f()}now=to};
  return{c,tones,track,run,tx:on=>{c.tx=on;c.showTx()},now:()=>now/1000}}
{const m=make();m.tx(true);a.strictEqual(m.tones.length,1);a.ok(m.tones[0].end+.02<.35,"aloitusääni ehtisi lähetykseen");
  m.track.enabled=true;m.run(5000);m.tx(false);a.strictEqual(m.tones.length,2);a.ok(m.tones[1].t>=m.now()+.15,"lopetusääni liian aikaisin");
  // uusi lähetys heti perään: vanha ääni loppuu
  m.run(50);m.tx(true);a.ok(m.tones[1].end<=m.now())}
{const m=make();m.tx(true);m.track.enabled=true;m.run(159900);a.strictEqual(m.tones.length,1);m.run(150);a.strictEqual(m.track.enabled,false,"mikrofoni auki varoituksen aikana");
  const end=Math.max(...m.tones.map(o=>o.end));a.ok(end<160.42);m.run(500);a.strictEqual(m.track.enabled,true,"mikrofoni jäi kiinni")}
{const m=make();m.tx(true);m.run(160050);m.track.enabled=false;m.tx(false);m.run(1000);a.strictEqual(m.track.enabled,false,"mikrofoni aukesi lähetyksen jälkeen")}
{const m=make();m.tx(true);m.c.txBad=true;m.tx(false);a.strictEqual(m.tones.length,4);m.tx(true);m.tx(false);a.strictEqual(m.tones.length,6)}
a.strictEqual((()=>{const m=make({},.35);m.tx(true);return m.tones.length})(),0,"hidas äänilaite");
a.strictEqual((()=>{const m=make({beep:false});m.tx(true);m.run(170000);m.tx(false);return m.tones.length})(),0);
console.log("OK beep");
