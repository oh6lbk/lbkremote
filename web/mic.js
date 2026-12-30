"use strict";
// Mikrofonin valinta ja sen oma vahvistus. Vahvistus muistetaan mikrofonikohtaisesti, joten puhelimen oman
// mikrofonin taso ei muutu, kun hiljaista Bluetooth-mikrofonia nostetaan.
let micBusy=false,micTry="",gainT;
const micName=()=>mic?mic.getAudioTracks()[0].label:"";
const micList=async()=>(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==="audioinput"&&d.label&&d.deviceId!=="default"&&d.deviceId!=="communications");
// valittu mikrofoni; ellei ole valittu ja mikrofonin PTT-painike on käytössä, sama Bluetooth-mikrofoni
const micWant=l=>l.find(d=>d.label===P.mic)||(!P.mic&&P.bt&&l.find(d=>/bluetooth/i.test(d.label)))||null;
async function openMic(){
  const get=id=>navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false,channelCount:1,...(id?{deviceId:{exact:id}}:{})}});
  let w=micWant(await micList());if(w)try{return await get(w.deviceId)}catch(_){}
  const s=await get();if(w)return s;w=micWant(await micList());     // nimet näkyvät vasta luvan jälkeen
  if(!w||w.label===s.getAudioTracks()[0].label)return s;
  s.getTracks().forEach(t=>t.stop());try{return await get(w.deviceId)}catch(_){return get()}}
const micGain=()=>(P.mg&&P.mg[micName()])||0;
function sendGain(){clearTimeout(gainT);gainT=setTimeout(()=>send("mboost",10**(micGain()/20)),60)}
function showMic(){const n=micName(),g=micGain();$("mgain").value=g;$("mgain").disabled=!n;txt($("mgainTxt"),"+"+g);txt($("micTxt"),n?T("Käytössä: {0}",n):"");sendGain();if(n&&n!==showMic.last){showMic.last=n;send("cwlog","mikrofoni: "+n)}}
$("mgain").oninput=e=>{const n=micName();if(!n)return;P.mg={...P.mg,[n]:+e.target.value};keep();showMic()};
async function swapMic(){if(micBusy||tx||!listening)return;micBusy=true;
  try{if(mic)mic.getTracks().forEach(t=>t.stop());mic=null;const s=await openMic();if(!listening){s.getTracks().forEach(t=>t.stop());return}mic=s;await call()}
  catch(_){toast(T("Mikrofoni ei auennut"))}finally{micBusy=false;showMic()}}
$("micBtn").onclick=async()=>{if(tx||micBusy)return;if(!listening||!mic){toast(T("Paina ensin Kuuntele"));return}
  const l=await micList();if(l.length<2){toast(T("Vain yksi mikrofoni on käytettävissä"));return}
  P.mic=l[(l.findIndex(d=>d.label===micName())+1)%l.length].label;keep();await swapMic()};
// Bluetooth-mikrofoni voi yhdistyä tai kadota kesken kuuntelun; samaa ei yritetä heti uudelleen
if(navigator.mediaDevices)navigator.mediaDevices.addEventListener("devicechange",()=>setTimeout(async()=>{if(!listening||tx||micBusy)return;
  const w=micWant(await micList()),gone=mic&&mic.getAudioTracks()[0].readyState==="ended",key=w?w.label:"";if(!gone&&(!w||w.label===micName()||micTry===key))return;
  micTry=key;setTimeout(()=>{micTry=""},15000);swapMic()},800));
