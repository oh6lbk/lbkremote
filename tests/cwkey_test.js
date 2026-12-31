// Äänisäikeen avain: kello etenee näyte kerrallaan, joten mitat ovat tarkkoja
const a=require("assert");require("../web/cw.js");globalThis.Cw=require("../web/cw.js");
globalThis.sampleRate=48000;globalThis.currentFrame=0;let P;globalThis.AudioWorkletProcessor=class{constructor(){this.port={out:[],postMessage(m){this.out.push(m)}}}};
globalThis.registerProcessor=(n,c)=>P=c;require("../web/cwkey.js");
function play(steps,ms,dot=120){currentFrame=0;const p=new P(),marks=[];let on=0,at=0;steps=[...steps];
  while(currentFrame<ms*48){while(steps.length&&steps[0][0]*48<=currentFrame)p.port.onmessage({data:{...steps.shift()[1],dot}});
    const o=new Float32Array(128);p.process([],[[o]]);if(p.on!==on){marks.push((on?"+":"-")+Math.round((currentFrame-at)/48));on=p.on;at=currentFrame}currentFrame+=128}
  return[p.port.out.filter(m=>m.send).map(m=>m.send),marks.slice(1)]}
const near=(m,w)=>{a.strictEqual(m.length,w.length,m.join(" "));m.forEach((x,i)=>{a.strictEqual(x[0],w[i][0]);a.ok(Math.abs(Math.abs(+x)-Math.abs(+w[i]))<=6,m.join(" "))})};
let [s,m]=play([[100,{k:".",on:true}],[600,{k:".",on:false}]],3000);a.deepStrictEqual(s,["..."," "]);near(m,["+120","-120","+120","-120","+120"]);
[s,m]=play([[0,{k:"-",on:true}],[30,{k:".",on:true}],[1230,{k:".",on:false}],[1231,{k:"-",on:false}]],4000);a.deepStrictEqual(s,["-.-."," "]);near(m,["+360","-120","+120","-120","+360","-120","+120"]);
[s]=play([[0,{k:"1",on:true,when:0}],[100,{k:"1",on:false,when:100}],[200,{k:"1",on:true,when:200}],[560,{k:"1",on:false,when:560}]],3000);a.deepStrictEqual(s,[".-"," "]);
[s,m]=play([[0,{k:"-",on:true}],[50,{stop:1}]],2000);a.deepStrictEqual(s,[]);
// CQ eri tavoilla. dot 100: C = viiva 0-300, piste 400-500, viiva 600-900, piste 1000-1100, seuraava alkaisi 1200
const cq=(ev,want,why)=>{const[s]=play(ev.map(([at,k,on])=>[at,{k,on}]),4000,100);a.strictEqual(s.join("").trim(),want,why)};
cq([[0,"-",true],[40,".",true],[1150,".",false],[1150,"-",false]],"-.-.","puristus ajoissa");
cq([[0,"-",true],[40,".",true],[1060,".",false],[1290,"-",false]],"-.-.","puristus, viiva irti myöhässä");
cq([[0,"-",true],[300,".",true],[380,".",false],[900,".",true],[980,".",false],[1280,"-",false]],"-.-.","viiva pohjassa, piste napautuksina, myöhässä");
cq([[0,"-",true],[340,".",true],[420,".",false],[610,"-",false],[700,"-",true],[930,"-",false],[950,".",true],[1040,".",false]],"-.-.","napautus kerrallaan, hitaasti");
cq([[0,"-",true],[250,"-",false],[300,".",true],[390,".",false],[520,"-",true],[800,"-",false],[880,".",true],[960,".",false]],"-.-.","napautus kerrallaan, etuajassa");
cq([[0,"-",true],[750,".",true],[830,".",false],[1230,"-",false]],"--.-","Q: viiva pohjassa, piste väliin");
cq([[0,"-",true],[100,"-",false],[150,"-",true],[250,"-",false]],"--","M kahdella napautuksella");
cq([[0,".",true],[460,".",false]],"...","S pohjassa");cq([[0,".",true],[410,".",false]],"...","S irti heti kolmannen alettua");
cq([[0,".",true],[60,".",false],[90,"-",true],[400,"-",false]],".-","A");cq([[0,"-",true],[250,"-",false],[290,".",true],[380,".",false]],"-.","N");
// bug: pisteet itsestään, viiva käsin; viiva ei toistu eikä puristus vuorottele. dot 100
const bug=(ev,want,why,tones)=>{const[s,m]=play(ev.map(([at,k,on])=>[at,{k,on,bug:true}]),5000,100);a.strictEqual(s.join("").trim(),want,why);if(tones)near(m,tones)};
bug([[0,"-",true],[1500,"-",false]],"-","pitkä painallus on yksi viiva",["+1500"]);
bug([[0,".",true],[460,".",false]],"...","pisteet toistuvat",["+100","-100","+100","-100","+100"]);
bug([[0,"-",true],[320,"-",false],[420,".",true],[480,".",false],[640,"-",true],[930,"-",false],[1030,".",true],[1080,".",false]],"-.-.","C");
bug([[0,"-",true],[300,"-",false],[420,"-",true],[700,"-",false],[820,"-",true],[1150,"-",false]],"---","O");
bug([[0,".",true],[250,".",false],[270,"-",true],[700,"-",false]],"..-","viiva painettu pisteen soidessa",["+100","-100","+100","-100","+300"]);
bug([[0,".",true],[20,".",false],[40,"-",true],[80,"-",false]],".-","nopea viivan napautus ei katoa",["+100","-100","+300"]);
bug([[0,"-",true],[100,".",true],[500,"-",false],[850,".",false]],"-..","puristus: viiva loppuun, sitten pisteet",["+500","-100","+100","-100","+100"]);
bug([[0,"-",true],[300,"-",false],[1300,"-",true],[1600,"-",false]],"- -","sanaväli");
bug([[0,"-",true],[300,"-",false],[560,"-",true],[860,"-",false]],"--","kirjain ei katkea hitaaseen väliin");
[s]=play([[0,{k:"-",on:true,bug:true}],[200,{stop:1}],[400,{k:"-",on:false,bug:true}],[1000,{k:".",on:true,bug:false}],[1010,{k:"-",on:true,bug:false}],[1380,{k:".",on:false}],[1381,{k:"-",on:false}]],4000,100);a.deepStrictEqual(s,[".-"," "]);
console.log("OK cwkey");
