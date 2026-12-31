"use strict";
// CW kirjoittamalla: iso lukuikkuna ja oma näppäimistö. Käyttää app.js:n ja extra.js:n apuja.
let typing=false,tyBuf="",tySent="",tyN=0,tyOn=false,live=false;   // live: jokainen kirjain lähtee heti; sivun avaus aloittaa aina ilman sitä
const KB=["1234567890","QWERTYUIOP","ASDFGHJKLÖ","ZXCVBNMÄ?<","/= ,."];
const TY_OK=/^[A-ZÅÄÖ0-9?\/=,.+:()@-]$/;

// palvelin saa aina koko lähettämättömän tekstin ja tiedon, montako merkkiä on jo kuitattu tälle sivulle
function typeTell(){if(tyOn)send("type",tyBuf,{n:tyN})}
function typeKey(c){
  if(c==="<"){if(!tyBuf)return;tyBuf=tyBuf.slice(0,-1)}
  else{c=c.toUpperCase();if(tyBuf.length>=400||!(c===" "?tyBuf?!tyBuf.endsWith(" "):tyOn:TY_OK.test(c)))return;tyBuf+=c}
  typeTell();typeDraw();if(c!=="<")typeOn()}
// suorassa lähetyksessä kirjain aloittaa lähetyksen itse, jos se ei ole jo käynnissä
function typeOn(){if(live&&typing&&!tyOn&&playing===null&&tyBuf.trim())typeGo()}
// palvelin kertoo jokaisen lähteneen merkin: se siirtyy lähetettyjen puolelle
function typeSent(c){if(!tyOn)return;tyN++;tySent=(tySent+c).slice(-60);if(tyBuf[0]===c)tyBuf=tyBuf.slice(1);else typeTell();typeDraw()}
// katkaistun suoran lähetyksen loppu ei saa lähteä seuraavan kirjaimen mukana
function typeEnd(done){if(!tyOn)return;tyOn=false;tyBuf=live&&!done?"":tyBuf.trimStart();if(tySent&&!tySent.endsWith(" "))tySent+=" ";typeDraw()}
function typeGo(){if(playing!==null){msgStop();return}if(P.train){toast(T("Harjoittelu on päällä: viestiä ei lähetetä"));return}
  if(!tyBuf.trim()){toast(T("Kirjoita ensin teksti"));return}if(tx||!ready())return;
  cwEnd();tapeStop();send("mhold");if(!send("type",tyBuf,{n:0,go:true}))return;tyN=0;tyOn=true;
  clearInterval(msgT);msgT=setInterval(()=>send("mhold"),200);playing="type";setTimeout(()=>{if(playing==="type"&&!onAir){typeEnd();msgDone()}},4000);showMsgs();showTx();typeDraw()}
function typeDraw(){const b=$("tyTxt"),on=playing!==null;b.textContent="";b.append(el("i","",tySent),el("span","",tyBuf),el("u"));if(!tySent&&!tyBuf)b.append(el("small","",T(live?"Kirjaimet lähtevät heti":"Kirjoita ja paina Lähetä")));b.scrollTop=b.scrollHeight;
  $("tyLive").classList.toggle("on",live);$("tyGo").classList.toggle("on",on);txt($("tyGo"),T(on?"Lopeta":"Lähetä"))}

for(const row of KB){const r=el("div");for(const c of row){const b=el("button","",c==="<"?"⌫":c===" "?T("Väli"):c);if(c===" ")b.className="sp";if(c==="<")b.setAttribute("aria-label",T("Poista merkki"));
  let t;const stop=()=>{clearTimeout(t);b.classList.remove("on")};
  b.onpointerdown=e=>{e.preventDefault();stop();b.classList.add("on");if(navigator.vibrate)navigator.vibrate(8);typeKey(c);if(c==="<"){const go=()=>{typeKey(c);t=setTimeout(go,70)};t=setTimeout(go,450)}};
  for(const n of ["pointerup","pointercancel","pointerleave"])b.addEventListener(n,stop);b.oncontextmenu=e=>e.preventDefault();b.onclick=e=>{if(!e.detail)typeKey(c)};r.append(b)}$("kb").append(r)}
$("tyGo").onclick=typeGo;
$("tyLive").onclick=()=>{live=!live;$("tyLive").blur();if(live)tyBuf="";typeTell();typeDraw();toast(T(live?"Suora lähetys: jokainen kirjain lähtee heti, kun painat sitä":"Suora lähetys pois: teksti lähtee, kun painat Lähetä"))};
// tietokoneen tai puhelimeen liitetyn näppäimistön kirjaimet menevät samaan tekstiin
addEventListener("keydown",e=>{if(!typing||!isCw()||e.ctrlKey||e.metaKey||e.altKey&&!e.getModifierState("AltGraph")||e.target.closest&&e.target.closest("input"))return;
  if(e.key==="Escape"){e.preventDefault();msgStop()}else if(e.key==="Enter"){e.preventDefault();if(!e.repeat&&playing===null)typeGo()}
  else if(e.key==="ArrowLeft"||e.key==="ArrowRight"){e.preventDefault();turn(e.key==="ArrowLeft"?-1:1)}
  else if(e.key==="Backspace"){e.preventDefault();typeKey("<")}else if(e.key.length===1){e.preventDefault();if(!e.repeat)typeKey(e.key)}});

// taajuus ison lukuikkunan ja kirjoituksen aikana: nuolet virittävät, keskeltä vaihtuu askel
function typeFreq(){if(!typing&&!P.big)return;txt($("tyStep").firstChild,st.freq?mhz(now()).slice(0,-1):"–");txt($("tyStep").lastChild,P.step<1000?P.step+" Hz":(P.step/1000).toLocaleString(P.en?"en":"fi")+" kHz")}
$("tyStep").onclick=()=>{P.step={10:100,100:500,500:1000}[P.step]||10;keep();show();paint();typeFreq()};

// iso lukuikkuna tulee välilehtien paikalle ja näppäimistö CW-näppäinten paikalle
function showType(){const c=isCw(),k=c&&typing,big=c&&(typing||!!P.big);$("app").classList.toggle("cwbig",big);$("app").classList.toggle("cwtype",k);
  $("cwType").hidden=!k;$("tyTune").hidden=!big;if(big)typeFreq();if(c){$("keys").hidden=$("kNum").hidden=k}$("hear").hidden=k;$("rdBig").hidden=k;
  txt($("rdBig"),big?T("Takaisin"):"▲");$("rdBig").setAttribute("aria-label",T(big?"Takaisin":"Suurenna lukuikkuna"));txt($("kbBtn"),k?T("Takaisin"):"ABC");$("kbBtn").setAttribute("aria-label",T(k?"Takaisin":"Kirjoita CW:tä näppäimistöllä"));$("kbBtn").classList.toggle("on",k);
  if(!c&&typing){typing=false;showType()}}
function readBottom(){const b=$("rdTxt");b.scrollTop=b.scrollHeight}
$("kbBtn").onclick=()=>{if(typing){typeLeave();return}cwEnd();typing=true;$("kbBtn").blur();typeDraw();showCw();paint();readBottom()};
$("rdBig").onclick=()=>{P.big=!P.big;if(P.big&&P.read===false)$("rdOn").click();keep();showCw();paint();readBottom()};
// Takaisin ja välilehti palauttavat tavallisen näkymän; kirjoitettu teksti säilyy ja ABC palaa siihen
function typeLeave(){if(typing){msgStop();typing=false}P.big=false;$("kbBtn").blur();keep();showCw();paint();readBottom()}
$("tabs").addEventListener("click",e=>{if(isCw()&&P.big&&e.target.closest("button"))typeLeave()});
$("rdTxt").onclick=()=>{if(!P.big&&!typing)$("rdBig").click()};
