// Langallinen mikrofoni: kuulokeliitäntä ja latausliitännän sovitin löytyvät, ja PTT irtoaa, kun johto irrotetaan
const fs=require("fs"),vm=require("vm"),a=require("assert"),src=fs.readFileSync(__dirname+"/../web/wire.js","utf8");
async function run(labels,want){
  const b={classList:{toggle(){}}},log=[],app={setWire(){},plugged:()=>c.on};
  const c=vm.createContext({P:{wire:"hold"},LbkApp:app,on:true,$:()=>b,T:s=>s,txt(){},toast(){},keep(){},show(){},send:(k,v)=>log.push(v),checkMic:async()=>{},micTry:0,tx:false,tailT:0,st:{},document:{hidden:false},
    micList:async()=>labels.map(label=>({label})),Date:{now:()=>c.now},now:1e6,setTimeout:f=>setTimeout(f,0),clearTimeout,key(){c.tx=true},release(){c.tx=false},unkey(){c.tx=false}});
  c.window=c;vm.runInContext(src,c);await new Promise(r=>setTimeout(r,150));
  a.strictEqual(c.P.mic,want);
  c.appWire(true,"x");a.strictEqual(c.tx,true);c.now+=900;c.appWire(false,"x");a.strictEqual(c.tx,false);
  c.appWire(true,"x");c.on=false;c.appPlug(false);a.strictEqual(c.tx,false,"lähetys jäi päälle johdon irrotessa");
  // pulssi: kahden jälkeen tapa vaihtuu itse, ja lähetys kestää pulssista pulssiin
  c.on=true;const puls=()=>{c.now+=1500;c.appWire(true,"x");c.now+=9;c.appWire(false,"x")};
  puls();a.strictEqual(c.tx,false);puls();a.strictEqual(c.P.wire,"tap");a.strictEqual(c.tx,false);
  puls();a.strictEqual(c.tx,true);c.now+=20000;a.strictEqual(c.tx,true);puls();a.strictEqual(c.tx,false);
  puls();a.strictEqual(c.tx,true);c.tx=false;puls();a.strictEqual(c.tx,false,"napin päästäminen aloitti lähetyksen");puls();a.strictEqual(c.tx,true);puls();a.strictEqual(c.tx,false);
  puls();c.on=false;c.appPlug(false);a.strictEqual(c.tx,false);c.appPlug(true);puls();a.strictEqual(c.tx,true);puls();
  b.onclick();a.strictEqual(c.P.mic,undefined);return log}
(async()=>{await run(["Speakerphone","Wired headset"],"Wired headset");await run(["Speakerphone","USB audio"],"USB audio");
  a.ok((await run(["Speakerphone"],undefined)).some(x=>/ei luettelossa: Speakerphone/.test(x)));console.log("OK wire")})().catch(e=>{console.error(e);process.exit(1)});
