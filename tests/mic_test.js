// Mikrofoni avataan oikealla tavalla: puhelutapa (echoCancellation) myös silloin, kun laite on puhelimen "Oletus"
const fs=require("fs"),vm=require("vm"),a=require("assert"),src=fs.readFileSync(__dirname+"/../web/mic.js","utf8");
const BT={kind:"audioinput",label:"Bluetooth headset",deviceId:"b"},SP={kind:"audioinput",label:"Speakerphone",deviceId:"s"},DEF={kind:"audioinput",label:"Oletus",deviceId:"default"};
const RAD={kind:"audioinput",label:"Mikrofoni (USB Audio CODEC ) (08bb:2901)",deviceId:"r"},MIX={kind:"audioinput",label:"Stereo Mix (Realtek)",deviceId:"m"},ARR={kind:"audioinput",label:"Mikrofonijono (Intel)",deviceId:"a"};
async function open(ua,P,list,first="Oletus",pc=false){
  const el=new Proxy({},{get:(_,k)=>k==="classList"?{toggle(){}}:undefined,set:()=>true});let live=0;
  const nav={userAgent:ua,mediaDevices:{addEventListener(){},enumerateDevices:async()=>list,getUserMedia:async({audio:q})=>{live++;const d=q.deviceId?list.find(x=>x.deviceId===q.deviceId.exact):{label:first};
    const t={label:d.label,ec:q.echoCancellation,readyState:"live",stop(){live--}};return{getAudioTracks:()=>[t],getTracks:()=>[t]}}}};
  const c=vm.createContext({navigator:nav,P,$:()=>el,setInterval(){},setTimeout,clearTimeout,mic:null,tx:false,listening:true});vm.runInContext(src+";radioPc="+pc,c);
  const t=(await vm.runInContext("openMic()",c)).getAudioTracks()[0];a.strictEqual(live,1,"vanha mikrofoni jäi auki");return[t.label,t.ec]}
(async()=>{const A="Mozilla (Linux; Android 15)",W="Mozilla (Windows NT 10.0)";
  a.deepStrictEqual(await open(A,{},[DEF,SP]),["Oletus",true]);
  a.deepStrictEqual(await open(A,{mv:{Oletus:false}},[DEF,SP]),["Oletus",false]);
  a.deepStrictEqual(await open(A,{mic:"Speakerphone"},[DEF,SP,BT]),["Speakerphone",true]);
  a.deepStrictEqual(await open(A,{bt:true},[DEF,SP,BT]),["Bluetooth headset",true]);
  a.deepStrictEqual(await open(W,{},[DEF,SP]),["Oletus",false]);
  a.deepStrictEqual(await open(W,{mv:{Oletus:true}},[DEF,SP]),["Oletus",true]);
  a.deepStrictEqual(await open(W,{bt:true},[DEF,BT]),["Bluetooth headset",true]);
  // radion äänikorttia ei käytetä mikrofonina koneella, jossa radio on kiinni
  a.deepStrictEqual(await open(W,{},[DEF,RAD,MIX,ARR],RAD.label,true),[ARR.label,false]);
  a.deepStrictEqual(await open(W,{mic:RAD.label},[DEF,RAD,MIX,ARR],"Oletus - "+RAD.label,true),[ARR.label,false]);
  a.deepStrictEqual(await open(W,{},[DEF,RAD,ARR],RAD.label),[RAD.label,false]);
  await a.rejects(open(W,{},[DEF,RAD,MIX],RAD.label,true));
  console.log("OK mic")})().catch(e=>{console.error(e);process.exit(1)});
