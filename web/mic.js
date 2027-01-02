"use strict";
// Mikrofonin valinta ja sen oma vahvistus. Vahvistus muistetaan mikrofonikohtaisesti, joten puhelimen oman
// mikrofonin taso ei muutu, kun hiljaista Bluetooth-mikrofonia nostetaan.
let micBusy=false,micTry=0,gainT;
const micName=()=>mic?mic.getAudioTracks()[0].label:"";
// Windowsissa radion äänikortti näkyy selaimelle mikrofonina, usein vielä oletuksena. Sitä ei koskaan käytetä puheeseen:
// radion vastaanottoääni lähtisi lähetykseen. Tilalle koneen oma mikrofoni, ei virtuaalilaitteita.
let radioPc=false;const isRadio=n=>radioPc&&/usb audio codec/i.test(n),VIRTUAL=/virtual|cable|stereo ?mix|crystalsound/i;
const micList=async()=>(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==="audioinput"&&d.label&&d.deviceId!=="default"&&d.deviceId!=="communications"&&!isRadio(d.label));
// valittu mikrofoni; ellei sitä ole saatavilla ja mikrofonin PTT-painike on käytössä, sama Bluetooth-mikrofoni
const micWant=l=>l.find(d=>d.label===P.mic)||(P.bt&&l.find(d=>/bluetooth/i.test(d.label)))||null;
// puhelutapa: puhelin avaa mikrofonin kuten puhelussa; oletus puhelimissa ja Bluetooth-mikrofoneilla, tietokoneen omalla ei
const PHONE=/Android|iPhone|iPad/.test(navigator.userAgent);
const micVoice=n=>P.mv&&n in P.mv?P.mv[n]:PHONE||/bluetooth/i.test(n);
async function openMic(){const s=await openAny(),n=s.getAudioTracks()[0].label;if(!isRadio(n))return s;
  s.getTracks().forEach(t=>t.stop());const w=(await micList()).find(d=>!VIRTUAL.test(d.label));if(!w)throw Error("vain radion äänikortti");
  return navigator.mediaDevices.getUserMedia({audio:{echoCancellation:micVoice(w.label),noiseSuppression:false,autoGainControl:false,channelCount:1,deviceId:{exact:w.deviceId}}})}
async function openAny(){
  const get=(id,name)=>navigator.mediaDevices.getUserMedia({audio:{echoCancellation:!!name&&micVoice(name),noiseSuppression:false,autoGainControl:false,channelCount:1,...(id?{deviceId:{exact:id}}:{})}});
  let w=micWant(await micList());if(w)try{return await get(w.deviceId,w.label)}catch(_){}
  const s=await get();if(w)return s;const l0=await micList();w=micWant(l0);     // nimet näkyvät vasta luvan jälkeen
  if(!w){const n=s.getAudioTracks()[0].label;w=micVoice(n)&&(l0.find(d=>d.label===n)||{label:n})}     // "Oletus" ei ole luettelossa: avataan ilman tunnusta
  if(!w||(w.label===s.getAudioTracks()[0].label&&!micVoice(w.label)))return s;
  s.getTracks().forEach(t=>t.stop());try{return await get(w.deviceId,w.label)}catch(_){return get()}}
const micGain=()=>(P.mg&&P.mg[micName()])||0,micTone=()=>(P.mt&&P.mt[micName()])||0;
function sendGain(){clearTimeout(gainT);gainT=setTimeout(()=>{send("mboost",10**(micGain()/20));send("mbright",micTone())},60)}
function showMic(){const n=micName(),g=micGain();$("mgain").value=g;$("mgain").disabled=!n;txt($("mgainTxt"),"+"+g);$("mtone").value=micTone();$("mtone").disabled=!n;txt($("mtoneTxt"),"+"+micTone());txt($("micTxt"),n?T("Käytössä: {0}",n):"");sendGain();const v=!!n&&micVoice(n);$("voiceBtn").classList.toggle("on",v);$("voiceBtn").disabled=!n;const id=n+(v?" puhelutapa":" suora");if(n&&id!==showMic.last){showMic.last=id;const q=mic.getAudioTracks()[0].getSettings();send("cwlog","mikrofoni: "+id+" "+(q.sampleRate||"?")+" Hz, kaiunpoisto "+q.echoCancellation+(globalThis.LbkApp?", sovellus "+LbkApp.version():", selain"))}}
$("mgain").oninput=e=>{const n=micName();if(!n)return;P.mg={...P.mg,[n]:+e.target.value};keep();showMic()};
$("mtone").oninput=e=>{const n=micName();if(!n)return;P.mt={...P.mt,[n]:+e.target.value};keep();showMic()};
async function swapMic(){if(micBusy||tx||!listening||onPhone)return;micBusy=true;
  try{if(mic)mic.getTracks().forEach(t=>t.stop());mic=null;const s=await openMic();if(!listening||onPhone){s.getTracks().forEach(t=>t.stop());return}mic=s;await call()}
  catch(_){toast(T("Mikrofoni ei auennut"))}finally{micBusy=false;showMic()}}
$("voiceBtn").onclick=async()=>{const n=micName();if(tx||micBusy||!n)return;P.mv={...P.mv,[n]:!micVoice(n)};keep();await swapMic()};
$("micBtn").onclick=async()=>{if(tx||micBusy)return;if(!listening||!mic){toast(T("Paina ensin Kuuntele"));return}
  const l=await micList();if(l.length<2){toast(T("Vain yksi mikrofoni on käytettävissä"));return}
  P.mic=l[(l.findIndex(d=>d.label===micName())+1)%l.length].label;keep();await swapMic()};
// Bluetooth otettiin pois käytöstä: laitteen oma mikrofoni käyttöön, jolloin puhelin siirtää kuunteluäänenkin takaisin.
// Jos lähetys on vielä päällä, checkMic vaihtaa sen jälkeen.
async function homeMic(){const own=(await micList()).filter(d=>!/bluetooth/i.test(d.label)),d=own.find(d=>/speaker/i.test(d.label))||own[0];
  if(!d){if(/bluetooth/i.test(P.mic||"")){delete P.mic;keep()}return}
  if(!/bluetooth/i.test(micName()+(P.mic||"")))return;
  P.mic=d.label;keep();micTry=0;await swapMic()}
// Bluetooth-mikrofoni voi yhdistyä tai kadota kesken kuuntelun. Puhelimen Chrome ei aina kerro siitä, joten
// tilanne katsotaan myös muutaman sekunnin välein; epäonnistunutta vaihtoa ei toisteta heti.
async function checkMic(){if(!listening||tx||micBusy||!mic)return;
  const w=micWant(await micList()),gone=mic&&mic.getAudioTracks()[0].readyState==="ended",now=Date.now();
  if(!listening||tx||micBusy||!mic||(!gone&&(!w||w.label===micName()))||now<micTry)return;micTry=now+8000;await swapMic()}
if(navigator.mediaDevices){navigator.mediaDevices.addEventListener("devicechange",()=>setTimeout(checkMic,800));setInterval(()=>{if(P.bt||P.mic)checkMic().catch(()=>{})},3000)}
