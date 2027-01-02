"use strict";
const $=id=>document.getElementById(id),st={},P=Object.assign({vol:100,hush:1,tab:"tune",step:100,three:true,light:false},JSON.parse(localStorage.getItem("lbk")||"{}"),window.LbkApp&&LbkApp.prefs?JSON.parse(LbkApp.prefs()||"{}"):{});
// kieli: vanhoilla laitteilla suomi, uusilla selaimen kielen mukaan
if(P.en===undefined)P.en=!localStorage.getItem("lbk")&&!(navigator.languages||[]).some(l=>/^fi/i.test(l));
const T=(s,...v)=>(P.en&&EN[s]||s).replace(/\{(\d)\}/g,(_,i)=>v[i]);
if(P.en){document.documentElement.lang="en";const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);while(w.nextNode()){const n=w.currentNode,s=n.data.trim();if(EN[s])n.data=n.data.replace(s,()=>EN[s])}for(const e of document.querySelectorAll("[aria-label]"))e.setAttribute("aria-label",T(e.getAttribute("aria-label")))}
const txt=(e,s)=>{if(e.textContent!==s)e.textContent=s};   // samaa tekstiä ei kirjoiteta uudelleen
const keep=()=>{const s=JSON.stringify(P);localStorage.setItem("lbk",s);if(window.LbkApp&&LbkApp.setPrefs)LbkApp.setPrefs(s)};if(window.LbkApp&&LbkApp.prefs&&!LbkApp.prefs())keep();
let txBad=false;     // lähetys katkesi muusta syystä kuin käyttäjän lopettamana (beep.js)
let ws,my,own=false,pc,mic,tx=false,lvl={rx:0,tx:0},mems=new Map(),busy=false,retry=0;
// puhelun aikana mikään ei lähetä: lukko on tässä, jotta se koskee jokaista lähetystapaa
let onPhone=false;const airs=(a,v,x)=>a==="ptt"||a==="tuner"&&v===2||a==="type"&&x&&x.go?!!v:["msg","cw","cwkey","tone","rec"].includes(a);
const send=(a,v,x)=>{if(onPhone&&airs(a,v,x))return false;if(ws&&ws.readyState===1){ws.send(JSON.stringify({a,v,...x}));return true}return false};
let toastT;function toast(t){$("toast").textContent=t;$("toast").classList.add("on");clearTimeout(toastT);toastT=setTimeout(()=>$("toast").classList.remove("on"),Math.max(3500,t.length*100))}

// ---------- kirjautuminen ----------
let beginT;const again=ms=>{clearTimeout(beginT);beginT=setTimeout(begin,ms)};
async function begin(){if(ws&&ws.readyState<2)return;let m;try{const c=new AbortController(),t=setTimeout(()=>c.abort(),5000);m=await(await fetch("/me",{cache:"no-store",signal:c.signal})).json();clearTimeout(t)}catch(e){again(2000);return}
  if(ws&&ws.readyState<2)return;
  $("gate").hidden=m.in;$("app").hidden=!m.in;
  if(m.in){connect();return}
  $("pinHelp").textContent=T(m.set?"Anna PIN":"Valitse oma PIN: 6–12 numeroa. Sitä kysytään jokaiselta uudelta laitteelta.");$("pin").focus()}
$("pinForm").onsubmit=async e=>{e.preventDefault();$("pinErr").textContent="";
  const r=await fetch("/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({pin:$("pin").value})}).catch(()=>null);
  $("pin").value="";if(!r){$("pinErr").textContent=T("Ei yhteyttä palvelimeen");return}
  if(r.ok){begin();return}const j=await r.json().catch(()=>({}));
  $("pinErr").textContent=T(j.locked?"Liian monta väärää yritystä. Odota hetki.":"PIN ei kelpaa")};
$("logout").onclick=async()=>{hangup();await fetch("/logout",{method:"POST"});location.reload()};

// ---------- yhteys ----------
let heard=0,lostAt=0,had=false;     // had: radio oli tällä sivulla kuuntelussa, kun yhteys katkesi
function connect(){heard=Date.now();const w=ws=new WebSocket(`${location.protocol==="https:"?"wss":"ws"}://${location.host}/ws`);ws.binaryType="arraybuffer";
  ws.onmessage=e=>{heard=Date.now();if(typeof e.data!=="string"){const d=new DataView(e.data);if(d.getUint8(0)===1&&!document.hidden){view.push(d.getUint32(1,true),d.getUint32(5,true),new Uint8Array(e.data,9));paint()}return}
    const m=JSON.parse(e.data);
    if(m.k==="hi"){halted=null;boots=false;my=m.id;own=m.own;$("call").textContent=m.call||"LBKREMOTE";retry=0;for(const k in st)delete st[k];Object.assign(st,m.d);m.mem.forEach(x=>mems.set(x.ch,x));prefs();setVol();showOwn();show();showMem();
      // palvelin käynnistyi uudelleen tai vapautti radion katkon aikana: kuunteleva sivu ottaa sen itse takaisin
      if(had&&listening&&!own&&lostAt&&Date.now()-lostAt<300000)send("take");had=false;
      if(lostAt){send("back",Math.round((Date.now()-lostAt)/1000),{hidden:document.hidden,listening});lostAt=0}
      if(listening)call();else if(sessionStorage.lbkListen){send("back",0,{loaded:true,discarded:!!document.wasDiscarded||killed});listen()}}
    else if(m.k==="st"){Object.assign(st,m.d);show()}
    else if(m.k==="lvl"){lvl=m;$("mic").style.width=tx?Math.min(100,m.tx/9830*100)+"%":"0"}
    else if(m.k==="own"){own=m.on;send("hush",P.hush);busy=false;if(!own){msgDone();for(const k in st)delete st[k];view.clear();unkey()}showOwn();show()}
    else if(m.k==="busy"){busy=true;showOwn()}
    else if(m.k==="mem"){mems.set(m.m.ch,m.m);showMem()}
    else if(m.k==="who"){if(m.id!==my)unkey(true)}
    else if(m.k==="cut"){txBad=true;unkey();cwCut();toast(T({swr:"Lähetys lopetettiin: SWR on yli 3. Tarkista antenni.",aika:"Lähetys lopetettiin: 3 minuuttia tuli täyteen.",yhteys:"Lähetys lopetettiin: yhteys katkesi hetkeksi.",usb:"Radion USB-yhteys katkesi lähetyksen aikana. Jos radio jäi lähettämään, sammuta se virtanapista. Pienennä tehoa.",teho:"Radion USB-yhteys katkesi lähetyksen aikana, joten teho pudotettiin puoleen: {0} %."}[m.why],st.power))}
    else if(m.k==="err"){txBad=true;unkey();cwCut();toast(T(m.t));showOwn()}
    else if(onExtra[m.k])onExtra[m.k](m)
    else if(m.k==="cw"){cwShow(m.t);typeSent(m.t)}
    else if(m.k==="rtc"&&pc)pc.setRemoteDescription({type:"answer",sdp:m.sdp}).then(thin).catch(e=>toast(T("Ääni: ")+e.message))};
  ws.onclose=()=>lost(w)}
function lost(w){if(w!==ws)return;ws=null;w.onmessage=w.onclose=null;w.close();if(!lostAt)lostAt=heard;if(own)had=true;own=false;
  txBad=true;unkey(true);cw.stop();typeEnd();msgDone();recStop(false);$("net").textContent=T("yhteys poikki, yritetään uudelleen");$("net").className="state";drop();if(!away)again(Math.min(8000,500*2**retry++))}
// yhteys voi kuolla hiljaa (puhelin nukkui, verkko vaihtui): palvelimelta kuuluu aina jotain 2 sekunnin välein
const alive=()=>{if(ws&&Date.now()-heard>7000)lost(ws)};setInterval(alive,1000);
addEventListener("online",alive);document.addEventListener("visibilitychange",()=>{if(!document.hidden)setTimeout(alive,300)});

// taustalle unohtunut sivu ei pidä radiota varattuna, ellei sillä kuunnella
let away=false,awayT;
document.addEventListener("visibilitychange",()=>{clearTimeout(awayT);if(document.hidden){awayT=setTimeout(()=>{if(!listening&&document.hidden&&ws){away=true;lost(ws)}},60000)}else if(away){away=false;lostAt=0;begin()}});

// ---------- ääni ----------
let listening=false;
async function call(){drop();if(onPhone)return;const c=pc=new RTCPeerConnection();
  c.ontrack=e=>{$("rx").srcObject=e.streams[0]||new MediaStream([e.track]);try{e.receiver.jitterBufferTarget=80}catch(_){}$("rx").play().catch(()=>toast(T("Napauta Kuuntele uudelleen")))};
  c.onconnectionstatechange=()=>{if(c===pc&&listening&&(c.connectionState==="failed"||c.connectionState==="disconnected"))setTimeout(()=>c===pc&&ws&&c.connectionState!=="connected"&&call(),c.connectionState==="failed"?1000:4000);show()};
  if(mic){mic.getAudioTracks()[0].enabled=false;c.addTransceiver(mic.getAudioTracks()[0],{direction:"sendrecv",streams:[mic]})}else c.addTransceiver("audio",{direction:"recvonly"});
  await c.setLocalDescription(await c.createOffer());
  if(c.iceGatheringState!=="complete")await new Promise(r=>{const t=setTimeout(r,1500);c.onicegatheringstatechange=()=>{if(c.iceGatheringState==="complete"){clearTimeout(t);r()}}});
  if(c===pc)send("rtc",0,{sdp:c.localDescription.sdp})}
// kuuntelun ja CW-sivuäänen voimakkuus tässä laitteessa; neliö tekee säätimestä korvalle tasaisen
// yli 100: palvelin vahvistaa äänen tälle laitteelle, koska selain osaa vain hiljentää
let boostT;
function setVol(){const v=P.vol<=100?(P.vol/100)**2:10**((P.vol-100)*.015);   // 100…200 = 0…+30 dB
  $("rx").volume=Math.min(1,v);clearTimeout(boostT);boostT=setTimeout(()=>send("boost",Math.max(1,v)),60);if(out)out.gain.value=Math.min(2,v);$("vol").value=P.vol;$("volTxt").textContent=P.vol}
$("vol").oninput=e=>{P.vol=+e.target.value;keep();setVol()};
// valinnat palvelimelle aina uuden yhteyden alussa, ennen ääniyhteyttä
function prefs(){send("hush",P.hush);sendGain();send("clean",!!P.clean);send("save",!!P.save);send("read",P.read!==false);if(P.dx)send("dx",true)}
function thin(){if(P.save&&pc)for(const s of pc.getSenders())if(s.track){const p=s.getParameters();if(p.encodings&&p.encodings[0]){p.encodings[0].maxBitrate=24000;s.setParameters(p).catch(()=>{})}}}
function drop(){if(pc){const c=pc;pc=null;c.close()}}
async function listen(){if(listening)return;if(onPhone){toast(T("Puhelu kesken"));return}
  if(navigator.mediaDevices)try{// ei selaimen omaa käsittelyä: se voimistaisi kaukaisetkin äänet
    mic=await openMic()}
  catch(e){mic=null;toast(T("Mikrofonia ei saatu: voit vain kuunnella"))}
  else toast(T("Mikrofoni vaatii https-osoitteen: voit vain kuunnella"));
  showMic();listening=true;sessionStorage.lbkListen=1;$("hear").classList.add("on");keepAlive(true);if(onPhone){if(mic)mic.getTracks().forEach(t=>t.stop());mic=null;if(still)still.pause()}await call()}
function hangup(){unkey();recStop(false);listening=false;delete sessionStorage.lbkListen;keepAlive(false);drop();if(mic)mic.getTracks().forEach(t=>t.stop());mic=null;$("hear").classList.remove("on")}
$("hear").onclick=()=>listening?hangup():listen();

// ---------- lähetys ----------
let holdT,micT,tailT=null,txAt=0;
function key(){if(tailT){clearTimeout(tailT);tailT=null;return}   // painettiin heti uudelleen: sama lähetys jatkuu
  if(onPhone){toast(T("Puhelu kesken: lähetys on lukossa"));return}if(msgStop())return;recStop(false);tapeStop();if(tx||!own||!st.link||isCw())return;
  if(!mic){toast(T("Paina ensin Kuuntele ja salli mikrofoni"));return}
  $("rx").muted=true;   // kaiutin hiljaa heti, mikrofoni auki vasta kun kaiuttimen loppuääni on vaiennut
  if(!send("ptt",true))return;tx=true;txAt=Date.now();clearTimeout(micT);micT=setTimeout(()=>{if(tx&&mic)mic.getAudioTracks()[0].enabled=true},350);holdT=setInterval(()=>{send("hold");if(P.lock)showTx()},200);showTx();if(navigator.vibrate)navigator.vibrate(25)}
// painikkeen vapautus: Bluetooth-mikrofonin ääni tulee myöhässä, joten lähetys jatkuu sen verran. Kaikki muu lopettaa heti (unkey)
const TAIL_BT=350;
function release(){if(!tx||tailT)return;if(/bluetooth/i.test(micName()))tailT=setTimeout(unkey,TAIL_BT);else unkey()}
function unkey(quiet){clearTimeout(tailT);tailT=null;if(!tx){return}tx=false;clearInterval(holdT);clearTimeout(micT);if(!quiet)send("ptt",false);
  if(mic)setTimeout(()=>{if(!tx&&mic)mic.getAudioTracks()[0].enabled=false},150);setTimeout(()=>{if(!tx)$("rx").muted=false},250);showTx()}
function showTx(){const m=playing!==null;$("ptt").classList.toggle("on",tx||m);$("pttTxt").textContent=m?T("VIESTI"):tx?T("LÄHETÄT"):"PTT";const s=Math.floor((Date.now()-txAt)/1000);
  txt($("pttSub"),P.lock&&tx&&!m?T("napauta lopettaaksesi")+" · "+Math.floor(s/60)+":"+String(s%60).padStart(2,"0"):T(m?"napauta lopettaaksesi":tx?"vapauta lopettaaksesi":P.lock?"napauta aloittaaksesi":"pidä painettuna"))}
// PTT-lukitus: napautus aloittaa ja toinen lopettaa. Heti perään tullut toinen napautus on vahinko, eikä se lopeta
function tap(){if(!tx)key();else if(Date.now()-txAt>400)release()}
{const b=$("ptt");b.onpointerdown=e=>{e.preventDefault();try{b.setPointerCapture(e.pointerId)}catch(_){}P.lock?tap():key()};
  for(const n of ["pointerup","pointercancel","lostpointercapture"])b.addEventListener(n,()=>{if(!P.lock)release()});b.oncontextmenu=e=>e.preventDefault();
  const typing=e=>e.target.closest&&e.target.closest("input,button");
  addEventListener("keydown",e=>{if(e.code==="Space"&&!typing(e)){e.preventDefault();if(!e.repeat)P.lock?tap():key()}});addEventListener("keyup",e=>{if(e.code==="Space"&&!P.lock)release()});
  $("lockBtn").onclick=()=>{if(tx)return;P.lock=!P.lock;keep();showLock();toast(T(P.lock?"PTT-lukitus: napautus aloittaa lähetyksen ja toinen lopettaa sen":"PTT lähettää vain, kun pidät sitä painettuna"))};
  addEventListener("blur",()=>{if(!(window.btTx&&btTx()))unkey()});document.addEventListener("visibilitychange",()=>{if(document.hidden)unkey()});addEventListener("pagehide",()=>unkey())}

function showLock(){$("lockBtn").classList.toggle("on",!!P.lock);showTx()}

// ---------- CW ----------
const isCw=()=>st.mode==="CW"||st.mode==="CW-R";
let ac,out,gain,node,cutT,quietT=0,cwText="",keyed=0,busyT=0;
const dot=()=>1200/(st.wpm||20);
function keyDown(){if(Date.now()-quietT>40){quietT=Date.now();send("cwkey",Math.round(5*dot()+200))}}   // palvelin hiljentää radion äänen
function side(on,ms){if(on)keyDown();if(gain){const t=ac.currentTime;gain.gain.cancelScheduledValues(t);gain.gain.setTargetAtTime(on?.25:0,t,.003);if(on&&ms)gain.gain.setTargetAtTime(0,t+ms/1000,.003)}}
// harjoittelussa merkki näytetään, mutta sitä ei lähetetä palvelimelle
function cwSend(c){if(P.train)cwShow(c===" "?c:Cw.sign(c));else send("cw",c)}
const plain=Cw.make({dot,tone:side,send:cwSend});   // varalla, jos äänisäiettä ei saa
const cw={paddle(k,on){const bug=P.keys===3;plain.bug(bug);node?tell({k,on,bug}):plain.paddle(k,on)},straight(on,when){node?tell({k:"1",on,when}):plain.straight(on,when)},
  stop(){plain.stop();busyT=0;if(node)node.port.postMessage({stop:1})},active:()=>node?Date.now()<busyT:plain.active()};
// mittaus lokiin: eteneekö puhelimen äänentoisto tasaisesti painalluksen jälkeen (sivun kello/toistettu ääni, ms)
let probing=false;
function probe(){if(probing||!ac)return;probing=true;const p=[],t0=performance.now(),go=()=>{const s=ac.getOutputTimestamp?ac.getOutputTimestamp():{contextTime:0,performanceTime:0};p.push([performance.now()-t0,s.performanceTime-t0,s.contextTime*1000,ac.currentTime*1000].map(Math.round).join("/"));
  if(performance.now()-t0<900)setTimeout(go,40);else{probing=false;send("cwlog",(node?"äänisäie ":"varalla ")+ac.state+" viive "+Math.round((ac.outputLatency||0)*1000)+" dot "+Math.round(dot())+" | "+toneLog.splice(0).join(" "))}};go()}
const toneLog=[];
function tell(m){if(m.on)probe();busyT=Date.now()+15*dot();if(m.on)keyDown();node.port.postMessage({...m,dot:dot()})}
async function sound(){if(ac){if(ac.state!=="running")ac.resume();return}
  ac=new AudioContext({latencyHint:"interactive"});const o=ac.createOscillator();out=ac.createGain();out.connect(ac.destination);setVol();gain=ac.createGain();gain.gain.value=0;o.frequency.value=600;o.connect(gain).connect(out);o.start();
  try{await ac.audioWorklet.addModule("/cw.js");await ac.audioWorklet.addModule("/cwkey.js");const n=new AudioWorkletNode(ac,"cwkey",{numberOfInputs:0,outputChannelCount:[1]});
    n.port.onmessage=({data:m})=>{if(m.at!==undefined&&toneLog.length<40)toneLog.push((m.mk||(m.tone?"+":"/"))+Math.round(m.at%1e5));if(m.mk)return;if(m.send){if(m.send===" ")busyT=0;cwSend(m.send)}else if(m.tone){busyT=Date.now()+15*dot();keyDown()}};n.connect(out);plain.stop();node=n}catch(e){console.warn("cw",e)}}
// ääni auki jo CW:tä valittaessa, ei vasta ensimmäisen merkin alkaessa
document.addEventListener("pointerup",()=>sound());
function cwShow(t){cwText=(cwText+t).slice(-40);$("cwOut").textContent=cwText}
function cwCut(){cw.stop();if(!isCw())return;clearTimeout(cutT);cutT=setTimeout(()=>send("ptt",false),1000)}   // SWR-lukko aukeaa vasta tauon jälkeen
const ready=()=>own&&st.link&&isCw()&&!onPhone;
function press(k,on,when){if(on&&msgStop())return;if(on&&!ready())return;if(on)sound();if(on&&raf){cancelAnimationFrame(raf);raf=0}if(on&&k==="1"&&navigator.vibrate)navigator.vibrate(8);$({".":"kDit","-":"kDah","1":"kOne"}[k]).classList.toggle("on",on);k==="1"?cw.straight(on,when):cw.paddle(k,on)}
for(const [id,k] of [["kDit","."],["kDah","-"],["kOne","1"]]){const b=$(id);b.onpointerdown=e=>{e.preventDefault();try{b.setPointerCapture(e.pointerId)}catch(_){}press(k,true,e.timeStamp)};for(const n of ["pointerup","pointercancel","lostpointercapture"])b.addEventListener(n,e=>b.classList.contains("on")&&press(k,false,e.timeStamp));b.oncontextmenu=e=>e.preventDefault()}
function cwEnd(){cw.stop();for(const id of ["kDit","kDah","kOne"])$(id).classList.remove("on")}
{const K={Space:"1",KeyZ:".",KeyX:"-"},ok=e=>K[e.code]&&isCw()&&!typing&&!(e.target.closest&&e.target.closest("input"));
  addEventListener("keydown",e=>{if(ok(e)&&!e.ctrlKey&&!e.metaKey){e.preventDefault();if(!e.repeat)press(K[e.code],true,e.timeStamp)}});
  addEventListener("keyup",e=>{const k=K[e.code];if(k&&isCw()&&!typing){e.preventDefault();press(k,false,e.timeStamp)}});
  addEventListener("blur",cwEnd);document.addEventListener("visibilitychange",()=>{if(document.hidden)cwEnd()})}
$("kNum").onclick=()=>{cwEnd();P.keys={2:3,3:1}[P.keys||2]||2;keep();showCw();toast(T(P.keys===1?"Käsiavain: lyhyt painallus on piste, pitkä viiva":P.keys===3?"Bug: pisteet tulevat itsestään, viiva kestää niin kauan kuin painat":"Iambic: pisteet ja viivat tulevat itsestään"))};
function wpm(d){const w=Math.max(6,Math.min(48,(st.wpm||20)+d));if(send("wpm",w)){st.wpm=w;showCw()}}
$("wDn").onclick=()=>wpm(-1);$("wUp").onclick=()=>wpm(1);
function showCw(){const c=isCw(),one=P.keys===1;if(!c&&keyed)cwEnd();keyed=c;document.querySelector("footer").classList.toggle("cw",c);$("cwRead").hidden=$("cwbar").hidden=$("keys").hidden=$("kNum").hidden=!c;$("ptt").hidden=$("tone").hidden=c;
  $("kDit").hidden=$("kDah").hidden=one;$("kOne").hidden=!one;$("kNumTxt").textContent=one?"1":"2";$("kNum").lastChild.textContent=T(one?"nappi":P.keys===3?"bug":"nappia");$("wTxt").textContent=(st.wpm||"–")+" WPM";showType()}
$("tone").onclick=()=>{if(st.mode!=="FM"){toast(T("1750 Hz toimii vain FM:llä"));return}send("tone")};

// ---------- taajuus ----------
let want=0,wantT=0,sendT=0,late;
const now=()=>Date.now()-wantT<700?want:st.freq||0;
function tune(f){if(!own||!st.link||tx)return;f=Math.max(30000,Math.min(74800000,Math.round(f)));want=f;wantT=Date.now();clearTimeout(late);
  const go=()=>{sendT=Date.now();send("freq",want)};Date.now()-sendT>60?go():late=setTimeout(go,60);showFreq();paint()}
function showFreq(){typeFreq();const s=String(now()).padStart(8,"0"),el=$("freq");if(!el.children.length){el.innerHTML=[0,1,".",2,3,4,".",5,6,7].map(d=>d==="."?"<i>.</i>":`<span data-d="${7-d}"></span>`).join("")}
  const blank=!st.freq;let lead=true;el.querySelectorAll("span").forEach((e,i)=>{const c=s[i];if(c!=="0"||i>=1)lead=false;txt(e,blank?"–":c);e.className=lead&&c==="0"?"dim":""})}
// Kosketus näyttöön: uusi taajuus kirjoitetaan siihen. 3,699 ja 3.699.000 ovat megahertsejä, 3699 kilohertsejä.
const readHz=t=>{const p=t.trim().replace(/[\s,]/g,".").split(".").filter(Boolean);if(!p.length||p.some(x=>/\D/.test(x)))return 0;
  const f=p.length>1||/[.,]/.test(t)?p.length>1?+(p[0]+"."+p.slice(1).join(""))*1e6:/^[.,]/.test(t.trim())?+("0."+p[0])*1e6:+p[0]*1e6:+p[0]<=74?+p[0]*1e6:+p[0]<=74800?+p[0]*1e3:+p[0];
  return f>=30000&&f<=74800000?Math.round(f):0};
function typeHz(){if(!own||!st.link||tx||$("hzIn"))return;const el=$("freq"),f=document.createElement("form"),i=document.createElement("input"),b=document.createElement("button");let done=false;
  f.id="hzForm";i.id="hzIn";i.inputMode="decimal";i.autocomplete="off";i.maxLength=12;i.enterKeyHint="go";i.placeholder=(now()/1e6).toFixed(3).replace(".",",");i.setAttribute("aria-label",T("Uusi taajuus megahertseinä"));b.textContent="OK";
  const end=()=>{if(done)return;done=true;el.classList.remove("typing");f.remove()};
  f.onsubmit=e=>{e.preventDefault();const hz=readHz(i.value);if(i.value.trim()&&!hz){toast(T("Taajuus ei kelpaa"));i.select();return}end();if(hz)tune(hz)};
  b.onpointerdown=e=>e.preventDefault();i.onblur=end;i.onkeydown=e=>{if(e.key==="Escape")end()};f.onclick=e=>e.stopPropagation();
  f.append(i,b);el.append(f);el.classList.add("typing");i.focus()}
$("freq").onclick=$("keyIn").onclick=typeHz;
$("freq").addEventListener("wheel",e=>{const s=e.target.closest("span");if(s){e.preventDefault();tune(now()-Math.sign(e.deltaY)*10**+s.dataset.d)}},{passive:false});
// SPLIT: kuuntelu omalla, lähetys toisella taajuudella
const mhz=f=>{const s=String(f).padStart(7,"0");return s.slice(0,-6)+"."+s.slice(-6,-3)+"."+s.slice(-3)};
function txTune(f){f=Math.round(f);if(!own||!st.link||tx||st.tx)return;if(!(f>=30000&&f<=74800000)||Math.abs(f-now())>1e6){toast(T("Lähetystaajuus saa olla enintään 1 MHz:n päässä"));return}st.tx_freq=f;send("txfreq",f);show()}
$("splitBtn").onclick=()=>{if(own&&st.link&&!st.tx)send("split",!st.split)};$("swap").onclick=()=>{wantT=0;if(!st.tx)send("swap")};
for(const b of document.querySelectorAll("#splitBar [data-k]"))b.onclick=()=>txTune((st.tx_freq||now())+b.dataset.k*1000);
$("txIn").onclick=()=>{const v=prompt(T("Lähetystaajuus megahertseinä, esim. 14,205"));if(v)txTune(parseFloat(v.replace(",","."))*1e6)};
function showSplit(){$("splitBtn").classList.toggle("on",!!st.split);$("splitBar").hidden=!st.split;$("txIn").textContent=st.tx_freq?mhz(st.tx_freq):"–"}
// RIT: vain kuuntelutaajuus siirtyy
function rit(v){if(own&&st.link)send("rit",v===false?false:Math.max(-9990,Math.min(9990,v)))}
$("ritBtn").onclick=()=>rit(st.rit_on?false:0);$("ritTxt").onclick=()=>rit(0);for(const b of document.querySelectorAll("[data-r]"))b.onclick=()=>rit((st.rit||0)+ +b.dataset.r);
function showRit(){$("ritBtn").classList.toggle("on",!!st.rit_on);$("ritBar").hidden=!st.rit_on;$("ritTxt").textContent=(st.rit>0?"+":st.rit<0?"−":"")+Math.abs(st.rit||0)+" Hz"}
// kuuntelun säädöt: jokainen painallus vaihtaa seuraavaan
const width=()=>{const w=st.width;return w===undefined||st.mode==="FM"?0:st.mode==="AM"?200+200*w:w<10?50+50*w:600+(w-10)*100};
const FRONT=[["off","pois"],["amp1","P.AMP 1"],["amp2","P.AMP 2"],["att","ATT 20 dB"]],front=()=>st.att?3:st.amp||0;
$("zeroBtn").onclick=()=>{if(tx||st.tx)return;send("zero")};$("filBtn").onclick=()=>send("fil",(st.filter||1)%3+1);$("frontBtn").onclick=()=>send("front",FRONT[(front()+1)%4][0]);$("notchBtn").onclick=()=>send("notch",!st.notch);$("agcBtn").onclick=()=>send("agc",(st.agc||0)%3+1);
const QUICK=[["filBtn",()=>["FIL"+(st.filter||"–")]],["frontBtn",()=>[["P.AMP","P.AMP1","P.AMP2","ATT"][front()],front()]],["nr",()=>["NR",st.nr]],["nb",()=>["NB",st.nb]],["notchBtn",()=>["NOTCH",st.notch]],["agcBtn",()=>["AGC-"+["–","F","M","S"][st.agc||0]]],["comp",()=>["COMP",st.comp]]].map(([id,f])=>{const b=document.createElement("button");b.className="chip";b.onclick=()=>$(id)?$(id).click():send(id,!st[id]);$("quick").append(b);return [b,id,f]});
function showRx(){const set=(id,x,on)=>{txt($(id).lastChild,x);$(id).classList.toggle("on",!!on)},w=width();
  set("filBtn","FIL"+(st.filter||"–")+(w?" "+(w<1000?w:(w/1000).toLocaleString(P.en?"en":"fi")+"k"):""));set("frontBtn",T(FRONT[front()][1]),front());set("notchBtn",T(st.notch?"päällä":"pois"),st.notch);set("agcBtn",st.agc?T(["","nopea","keski","hidas"][st.agc]):"–");
  $("cleanBtn").classList.toggle("on",!!P.clean);$("saveBtn").classList.toggle("on",!!P.save);txt($("lang"),P.en?"Suomeksi":"In English");txt($("style"),T(P.blue?"Ulkoasu: sininen":"Ulkoasu: vihreä"));
  for(const [b,,f] of QUICK){const [x,on]=f();txt(b,x);b.classList.toggle("on",!!on)}}
$("cleanBtn").onclick=()=>{P.clean=!P.clean;keep();send("clean",P.clean);show()};$("saveBtn").onclick=()=>{if(tx||playing!==null)return;P.save=!P.save;keep();send("save",P.save);if(listening)call();show()};
$("lang").onclick=()=>{if(tx)return;P.en=!P.en;keep();location.reload()};
const snap=f=>Math.round(f/P.step)*P.step;

// viritysnuppi: 30 askelta kierroksella; napit toistavat pohjassa
const turn=n=>tune(snap(now())+n*P.step);
{const c=$("knob");let id=null,a0,sum;const ang=e=>{const b=c.getBoundingClientRect();return Math.atan2(e.clientY-b.top-b.height/2,e.clientX-b.left-b.width/2)};
  c.onpointerdown=e=>{e.preventDefault();id=e.pointerId;try{c.setPointerCapture(id)}catch(_){}a0=ang(e);sum=0};
  c.onpointermove=e=>{if(e.pointerId!==id)return;const a=ang(e);let d=a-a0;if(d>Math.PI)d-=2*Math.PI;if(d<-Math.PI)d+=2*Math.PI;a0=a;sum+=d*15/Math.PI;const n=Math.trunc(sum);if(n){sum-=n;turn(n)}};
  c.onpointerup=c.onpointercancel=()=>id=null;c.addEventListener("wheel",e=>{e.preventDefault();turn(-Math.sign(e.deltaY))},{passive:false});
  c.onkeydown=e=>{const n={ArrowUp:1,ArrowRight:1,ArrowDown:-1,ArrowLeft:-1}[e.key];if(n){e.preventDefault();turn(n)}};
  for(const b of document.querySelectorAll("#vfo button,#tyTune [data-n]")){let t;const n=+b.dataset.n,stop=()=>clearTimeout(t);b.onpointerdown=e=>{e.preventDefault();try{b.setPointerCapture(e.pointerId)}catch(_){}turn(n);const go=()=>{turn(n);t=setTimeout(go,90)};stop();t=setTimeout(go,400)};
    b.onpointerup=b.onpointercancel=b.onlostpointercapture=stop;b.oncontextmenu=e=>e.preventDefault();b.onkeydown=e=>{if(e.key==="Enter")turn(n)};addEventListener("blur",stop)}}
let rigDial=null;   // IC-7300-näkymän oma nuppi (rig.js)
function knob(){const c=$("knob"),W=c.clientWidth;if(!W)return;const D=devicePixelRatio||1;if(c.width!==Math.round(W*D))c.width=c.height=Math.round(W*D);const g=c.getContext("2d"),s=getComputedStyle(document.documentElement),V=n=>s.getPropertyValue(n),R=W/2,rot=(now()/P.step%30)*Math.PI/15-Math.PI/2;
  g.setTransform(D,0,0,D,0,0);g.clearRect(0,0,W,W);g.translate(R,R);const disc=(r,f)=>{g.fillStyle=f;g.beginPath();g.arc(0,0,r,0,7);g.fill()};
  if(rigDial){rigDial(g,R,rot);return}
  disc(R,V("--card"));g.strokeStyle=V("--soft");g.lineWidth=1.5;for(let i=0;i<30;i++){const a=rot+i*Math.PI/15;g.beginPath();g.moveTo(Math.cos(a)*(R-7),Math.sin(a)*(R-7));g.lineTo(Math.cos(a)*(R-2),Math.sin(a)*(R-2));g.stroke()}
  disc(R-11,V("--raise"));g.strokeStyle=V("--line");g.stroke();g.fillStyle=V("--mint");g.beginPath();g.arc(Math.cos(rot)*(R-28),Math.sin(rot)*(R-28),10,0,7);g.fill()}

// ---------- spektri ----------
const view=Scope.make($("view"));view.three=P.three;let raf=0;
const PASS={LSB:[-2700,0],USB:[0,2700],CW:[-250,250],"CW-R":[-250,250],RTTY:[-250,250],"RTTY-R":[-250,250],AM:[-3000,3000],FM:[-6000,6000]};
function passband(){const w=width(),p=PASS[st.mode]||[0,0],r=st.rit_on&&!st.tx?st.rit||0:0,c=st.mode==="USB"?1500:st.mode==="LSB"?-1500:0;return (w?[c-w/2,c+w/2]:p).map(x=>x+r)}
function paint(){if(cw.active())return;if(!raf)raf=requestAnimationFrame(()=>{raf=0;view.marks=P.dx?spots:[];view.tune(now(),passband(),st.split?st.tx_freq:0);view.draw();knob();meter()})}
{const c=$("view");let x0,f0,id=null,moved;c.onpointerdown=e=>{id=e.pointerId;c.setPointerCapture(id);x0=e.clientX;f0=now();moved=false};
  c.onpointermove=e=>{if(e.pointerId!==id)return;if(Math.abs(e.clientX-x0)>7)moved=true;if(moved&&view.range())tune(snap(f0-(e.clientX-x0)/c.clientWidth*view.range()))};
  c.onpointerup=e=>{if(e.pointerId!==id)return;id=null;if(moved)return;const f=view.at(e.offsetX,e.offsetY);if(f){const s=P.dx&&e.offsetY<c.clientHeight*.3&&spots.filter(s=>Math.abs(s.f-f)<view.range()*.04).sort((a,b)=>Math.abs(a.f-f)-Math.abs(b.f-f))[0];if(s){goSpot(s);return}const m=st.mode;tune(snap(f+(m==="USB"?-1500:m==="LSB"?1500:0)))}};c.onpointercancel=()=>id=null}
const SPANS=[2500,5000,10000,25000,50000,100000,250000,500000];
function span(d){const i=SPANS.indexOf(st.span),n=SPANS[Math.max(0,Math.min(7,(i<0?5:i)+d))];send("span",n)}
$("spanDn").onclick=()=>span(-1);$("spanUp").onclick=()=>span(1);
$("v3d").onclick=()=>{P.three=!P.three;keep();view.three=P.three;show();paint()};

// ---------- näkymä ----------
const sTxt=r=>r<=120?"S"+Math.round(r/120*9):"S9+"+Math.round((r-120)/121*60);
const swr=r=>r<=48?1+r/96:r<=80?1.5+(r-48)/64:r<=120?2+(r-80)/40:3+(r-120)/40;
const watts=r=>Math.round(r<=143?r/143*50:50+(r-143)/70*50);
let ms=0;
function meter(){const c=$("sm"),W=c.clientWidth;if(!W)return;const D=devicePixelRatio||1;if(c.width!==Math.round(W*D)){c.width=Math.round(W*D);c.height=30*D}const g=c.getContext("2d"),s=getComputedStyle(document.documentElement),V=n=>s.getPropertyValue(n);
  g.setTransform(D,0,0,D,0,0);g.clearRect(0,0,W,30);const v=st.tx?(st.po||0)/213:(st.s||0)/241;ms=Math.min(1,Math.max(v,ms-.02));const n=Math.floor(W/7);
  for(let i=0;i<n;i++){const u=i/n;g.fillStyle=u<ms?V(st.tx||u>.5?"--tx":rigDial?"--lit":"--mint"):V("--raise");g.fillRect(i*7,0,5,14)}
  g.fillStyle=V("--soft");g.font="11px system-ui";g.textAlign="center";(st.tx?[[25,72],[50,143],[75,178],[100,213]].map(([t,r])=>[t+" W",r/213]):[["1",13],["3",40],["5",67],["7",93],["9",120],["+20",160],["+40",201]].map(([t,r])=>[t,r/241])).forEach(([t,x])=>x*W<W-14&&g.fillText(t,x*W,27));
  $("smTxt").textContent=st.link?(st.tx?watts(st.po||0)+" W":sTxt(st.s||0)):"–"}
setInterval(()=>{if(!document.hidden&&own&&!window.naviOn)paint()},100);
function chips(id,list,on,act){const b=$(id);if(!b.children.length)list.forEach(([t,v])=>{const x=document.createElement("button");x.textContent=t;x.onclick=()=>act(v);x._v=v;b.append(x)});for(const x of b.children)x.classList.toggle("on",on(x._v))}
const BANDS=[["160",1840e3,"LSB",1810e3,2000e3],["80",3699e3,"LSB",3500e3,3800e3],["60",5354e3,"USB",5351e3,5367e3],["40",7100e3,"LSB",7000e3,7200e3],["30",10136e3,"USB",10100e3,10150e3],["20",14200e3,"USB",14000e3,14350e3],["17",18130e3,"USB",18068e3,18168e3],["15",21250e3,"USB",21000e3,21450e3],["12",24950e3,"USB",24890e3,24990e3],["11",27555e3,"USB",26900e3,27900e3],["10",28500e3,"USB",28000e3,29700e3],["6",50150e3,"USB",50000e3,52000e3],["4",70200e3,"USB",70000e3,70500e3]];
P.last=P.last||{};
const band=f=>BANDS.find(b=>f>=b[3]&&f<=b[4]);
function goBand(b){const m=P.last[b[0]]||[b[1],b[2]];tune(m[0]);if(m[1]!==st.mode)send("mode",m[1],{data:false})}
const LV=[["power","Teho","","lvRadio"],["mic","MIC GAIN","","lvMic"],["comp_level","COMP","comp","lvMic"],["nr_level","NR","nr","lvRx"],["nb_level","NB","nb","lvRx"],["sql","SQL","","lvRx"],["rf","RF GAIN","","lvRx"]],levels=[];
{for(const [k,t0,sw,box] of LV){const t=T(t0);const d=document.createElement("div");d.className="lv";d.innerHTML=(sw?`<button>${t}</button>`:`<span>${t}</span>`)+`<input type="range" min="0" max="100" aria-label="${t}"><b></b>`;
  const r=d.querySelector("input");r.oninput=()=>{d.querySelector("b").textContent=r.value;clearTimeout(r._t);r._t=setTimeout(()=>send(k,+r.value),70);r._at=Date.now()};if(sw)d.firstChild.onclick=()=>send(sw,!st[sw]);d._k=k;d._s=sw;levels.push(d);$(box).append(d)}}
{const box=$("meters");for(const [k,t] of [["po","Teho"],["swr","SWR"],["alc","ALC"],["rx","Ääni"],["mc","Puhe"]]){const d=document.createElement("div");d.className="mm";d._k=k;d.innerHTML=`<span>${T(t)}</span><div><i></i></div><b></b>`;box.append(d)}}
function showMeters(){if(P.tab!=="met"&&innerWidth<900)return;for(const d of $("meters").children){const k=d._k,on=st.tx;let u=0,t="–";
  if(k==="po"&&on){u=(st.po||0)/213;t=watts(st.po||0)+" W"}else if(k==="swr"&&on){const v=swr(st.swr||0);u=(v-1)/4;t=v.toFixed(1)}else if(k==="alc"&&on){u=(st.alc||0)/120;t=Math.round(u*100)+" %"}else if(k==="rx"){u=lvl.rx/32767;t=Math.round(u*100)+" %"}else if(k==="mc"&&tx){u=lvl.tx/9830;t=Math.round(u*100)+" %"}
  d.querySelector("i").style.width=Math.min(100,u*100)+"%";d.querySelector("b").textContent=t;d.classList.toggle("hot",k==="swr"&&u>.5||k==="alc"&&u>1)}}
setInterval(showMeters,120);
function show(){if(st.freq&&!tx&&!scan.on){const b=band(st.freq);if(b&&st.mode){P.last[b[0]]=[st.freq,st.mode];keep()}}
  showFreq();txt($("modeTxt"),(st.mode||"–")+(st.data?" DATA":""));$("spanTxt").textContent=st.span?"±"+(st.span/1000).toLocaleString(P.en?"en":"fi")+" kHz":"–";$("v3d").classList.toggle("on",P.three);
  chips("steps",[[ "10 Hz",10],["100 Hz",100],["1 kHz",1000],["5 kHz",5000],["12,5",12500]],v=>v===P.step,v=>{P.step=v;keep();show()});
  chips("modes",["LSB","USB","CW","AM","FM","DATA"].map(x=>[x,x]),v=>v==="DATA"?st.data:v===st.mode&&!st.data,v=>v==="DATA"?send("mode",st.freq<1e7&&(st.freq<5e6||st.freq>6e6)?"LSB":"USB",{data:true}):send("mode",v,{data:false}));
  chips("bands",BANDS.map(b=>[b[0],b]),b=>band(now())===b,goBand);
  for(const d of levels){const r=d.querySelector("input"),v=st[d._k];if(v!==undefined&&Date.now()-(r._at||0)>900){r.value=v;txt(d.querySelector("b"),String(v))}if(d._s)d.firstChild.classList.toggle("on",!!st[d._s])}
  showCw();showSplit();showRit();showRx();showMsgs();showDx();rst();txt($("hush"),T(["Mikrofonin taustamelu: ei vaimennusta","Mikrofonin taustamelu: vaimennus","Mikrofonin taustamelu: vahva vaimennus"][P.hush]));
  $("tunerBtn").classList.toggle("on",st.tuner>0);
  const n=$("net");if(ws&&ws.readyState===1){const ok=own&&st.link;txt(n,T(!own?"radio on vapaana":!st.link?"radio ei vastaa":st.tx?"lähettää":listening&&pc&&pc.connectionState==="connected"?"kuuntelee":"yhdistetty"));n.className="state"+(ok?" ok":"")}paint()}
let halted=null,boots=false;
function showOwn(){$("idle").hidden=own;$("takeBtn").hidden=!!halted;$("ownBtn").textContent=own?T("Vapauta radio"):"";$("ownBtn").hidden=!own;$("takeBtn").disabled=false;$("takeBtn").textContent=T(busy?"Ota silti":"Ota radio käyttöön");
  $("idleTxt").textContent=T(boots?"Raspberry käynnistyy uudelleen. Sivu palaa itsestään parissa minuutissa.":halted?"Raspberry sammuu. Kun sen vihreä valo ei enää vilku, voit ottaa virtajohdon irti. Takaisin päälle: kytke virta uudelleen.":busy?"Toinen radio-ohjelma on käynnissä. Jos otat radion, sen yhteys katkeaa.":"Radio on vapaana. Ota se käyttöön, niin voit kuunnella ja lähettää.")}
$("takeBtn").onclick=()=>{$("takeBtn").disabled=true;$("takeBtn").textContent=T("Otetaan…");send("take",0,{force:busy})};
$("ownBtn").onclick=()=>{if(!tx)send("give")};
$("hush").onclick=()=>{P.hush=(P.hush+1)%3;keep();send("hush",P.hush);show()};
$("tunerBtn").onclick=()=>send("tuner",st.tuner?0:1);
$("tuneNow").onclick=()=>{if(confirm(T("Antennin viritys lähettää kantoaaltoa muutaman sekunnin. Jatketaanko?")))send("tuner",2)};
$("pwrOn").onclick=()=>send("radio",true);$("pwrOff").onclick=()=>{if(confirm(T("Sammutetaanko radio?")))send("radio",false)};
$("memLoad").onclick=()=>{send("mems");toast(T("Haetaan muistit radiosta"))};
$("memSave").onclick=()=>{const v=parseInt(prompt(T("Mihin muistipaikkaan (1–99) nykyinen taajuus tallennetaan?"))||"",10);if(!(v>=1&&v<=99))return;const o=mems.get(v);
  if(confirm(o&&!o.empty?T("Paikassa {0} on {1}. Korvataanko se?",v,(o.freq/1e6).toFixed(3)+" MHz "+o.name):o?T("Tallennetaanko paikkaan {0}?",v):T("Paikan {0} sisältöä ei ole haettu, ja se korvataan. Tallennetaanko?",v)))send("store",v)};
let memT;function showMem(){clearTimeout(memT);memT=setTimeout(()=>{const l=[...mems.values()].filter(m=>!m.empty).sort((a,b)=>a.ch-b.ch),b=$("mems");b.textContent="";
  if(!l.length){const p=document.createElement("p");p.className="none";p.textContent=T(mems.size?"Muistit ovat tyhjiä.":"Paina Hae muistit.");b.append(p)}
  for(const m of l){const x=document.createElement("button");x.className="mem";for(const [n,t] of [["i",m.ch],["span",m.name||m.mode],["b",(m.freq/1e6).toFixed(3)]]){const e=document.createElement(n);e.textContent=t;x.append(e)}x.onclick=()=>send("recall",m.ch);b.append(x)}},120)}
function tab(t){P.tab=t;keep();for(const b of $("tabs").children)b.classList.toggle("on",b.dataset.t===t);for(const p of document.querySelectorAll(".panel"))p.classList.toggle("on",p.id==="p-"+t);showDx();paint()}
// Säädöt on jaettu ryhmiin; viimeksi avattu pysyy auki
function group(g){P.grp=g;keep();for(const x of document.querySelectorAll("#p-set [data-g]"))x.tagName==="BUTTON"?x.classList.toggle("on",x.dataset.g===g):x.hidden=x.dataset.g!==g;$("p-set").scrollTop=0}
$("sets").onclick=e=>{const b=e.target.closest("button");if(b)group(b.dataset.g)};group(["mic","radio","app"].includes(P.grp)?P.grp:"rx");
$("tabs").onclick=e=>e.target.dataset.t&&tab(e.target.dataset.t);
// ulkoasu: vihreä tai sininen, kumpikin tummana ja vaaleana. Sinisessä tärkeimmät säädöt ovat pikarivillä taajuuden alla
function look(){const c=document.documentElement.classList,q=$("quick");c.toggle("light",P.light);c.toggle("blue",!!P.blue);q.hidden=!P.blue;view.bg=P.blue?"#0c0d10":"#06141a";
  const home=P.blue?q:document.querySelector(".side div");home.prepend($("ritBtn"),$("splitBtn"));home.append($("keyIn"));
  document.querySelector("meta[name=theme-color]").content=getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();showRx()}
$("look").onclick=()=>{P.light=!P.light;keep();look();paint()};$("style").onclick=()=>{P.blue=!P.blue;keep();look();paint();$("style").scrollIntoView({block:"nearest"})};
let lockW;async function awake(){try{if(!document.hidden)lockW=await navigator.wakeLock.request("screen")}catch(_){}}document.addEventListener("visibilitychange",awake);awake();
addEventListener("resize",paint);
