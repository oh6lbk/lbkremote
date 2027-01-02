"use strict";
// Viestit, DX-vihjeet ja loki. Käyttää app.js:n apuja.
const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
let msgs={cw:["","","",""],voice:[0,0,0]},playing=null,recording=null,editing=false,msgT,recT;

// ---------- viestit ----------
function msgStart(n){if(onPhone){toast(T("Puhelu kesken: lähetys on lukossa"));return}if(isCw()&&P.train){toast(T("Harjoittelu on päällä: viestiä ei lähetetä"));return}tapeStop();if(playing!==null||tx||!own||!st.link)return;if(isCw()?!msgs.cw[n]:!msgs.voice[n]){toast(T("Paina ensin Muokkaa ja tee viesti"));return}
  sound();send("mhold");if(!send("msg",n))return;clearInterval(msgT);msgT=setInterval(()=>send("mhold"),200);playing=n;setTimeout(()=>{if(playing===n&&!onAir)msgDone()},4000);showMsgs();showTx()}
let onAir=false;
function msgStop(){if(playing===null)return false;send("msgstop");msgDone();return true}
function msgDone(){clearInterval(msgT);playing=null;onAir=false;showMsgs();showTx()}
function onMsg(m){if(m.id!==my)return;if(m.n===null){typeEnd(m.done);msgDone();typeOn()}else onAir=true}
function recStop(ok){if(recording===null)return;clearTimeout(recT);const n=recording;recording=null;send("recend",ok);if(mic&&!tx)mic.getAudioTracks()[0].enabled=false;$("rx").muted=tx;showMsgs();if(ok)setTimeout(()=>{const a=new Audio("/puhe/"+(n+1)+".wav?"+Date.now());a.volume=Math.min(1,$("rx").volume);a.play().catch(()=>{})},700)}
function msgEdit(n){if(isCw()){const v=prompt(T("Kirjoita CW-viesti. Tyhjä teksti poistaa sen."),msgs.cw[n]);if(v!==null)send("cwset",n,{t:v});return}
  if(recording!==null){recStop(true);return}
  if(!mic||!listening){toast(T("Paina ensin Kuuntele ja salli mikrofoni"));return}
  if(tx||playing!==null||!send("rec",n))return;recording=n;$("rx").muted=true;mic.getAudioTracks()[0].enabled=true;toast(T("Nauhoitus on käynnissä, puhu nyt"));recT=setTimeout(()=>recStop(true),20000);showMsgs()}
function showMsgs(){const c=isCw(),b=$("msgs"),key=JSON.stringify([c,msgs,playing,recording,editing,P.en]);if(b._k===key)return;b._k=key;b.textContent="";
  (c?msgs.cw:msgs.voice).forEach((v,n)=>{const x=el("button",playing===n||recording===n?"on":"");x.append(el("i","",n+1),el("span","",playing===n?T("Lopeta"):recording===n?T("Lopeta nauhoitus"):c?v||T("tyhjä"):v?T("Puhe")+" · "+v.toLocaleString(P.en?"en":"fi")+" s":editing?T("Nauhoita"):T("tyhjä")));
    x.onclick=()=>{if(playing===n){msgStop();return}editing?msgEdit(n):msgStart(n)};b.append(x)});
  $("msgEdit").textContent=T(editing?"Valmis":"Muokkaa");$("msgEdit").classList.toggle("on",editing);$("msgHelp").textContent=T(editing?"Muokkaus: napauta viestiä. Puhe nauhoitetaan, eikä radio lähetä.":"Napautus lähettää viestin heti.")}
$("msgEdit").onclick=()=>{recStop(true);editing=!editing;showMsgs()};
document.addEventListener("visibilitychange",()=>{if(document.hidden){msgStop();recStop(false)}});addEventListener("pagehide",()=>{msgStop();recStop(false)});

// ---------- DX ----------
let spots=[],dxBad=false,dxGot=false;
function onDx(m){spots=m.l;dxBad=m.bad;dxGot=true;showDx();paint()}
function dxMode(s){if(/\b(FT8|FT4|RTTY|PSK\d*|JS8|MSK144|Q65)\b/i.test(s.n))return null;if(/\bCW\b/i.test(s.n))return "CW";if(/\b(SSB|USB|LSB)\b/i.test(s.n)||st.mode==="USB"||st.mode==="LSB")return s.f<1e7&&!(s.f>5e6&&s.f<6e6)?"LSB":"USB";return null}
function goSpot(s){const m=dxMode(s);tune(s.f);if(m&&m!==st.mode&&!st.data)send("mode",m,{data:false});$("qCall").value=s.c;worked()}
function showDx(){$("dxOn").classList.toggle("on",!!P.dx);$("dxBand").classList.toggle("on",!!P.dxBand);if(P.tab!=="dx")return;const b=$("dxs"),here=band(now()),l=P.dx?spots.filter(s=>!P.dxBand||here&&band(s.f)===here):[];
  const key=JSON.stringify([P.dx,P.dxBand&&here&&here[0],l,dxBad,dxGot,P.en]);if(b._k===key)return;b._k=key;b.textContent="";
  if(!l.length||dxBad)b.append(el("p","none",T(!P.dx?"Paina DX näkyviin. Lista haetaan HamQTH.comista.":dxBad?"Listaa ei saatu. Yritetään uudelleen.":dxGot?"Ei havaintoja tällä bandilla.":"Haetaan listaa…")));
  for(const s of l){const x=el("button","mem spot"),d=el("span");d.append(el("strong","",s.c),el("small","",[s.l,s.n].filter(Boolean).join(" · ")));x.append(el("i","",s.t.slice(0,2)+":"+s.t.slice(2)),d,el("b","",(s.f/1e6).toFixed(4)));x.onclick=()=>goSpot(s);b.append(x)}
  if(l.length)b.append(el("p","none",T("Lähde: HamQTH.com")))}
$("dxOn").onclick=()=>{P.dx=!P.dx;keep();send("dx",P.dx);showDx();paint()};$("dxBand").onclick=()=>{P.dxBand=!P.dxBand;keep();showDx()};

// ---------- loki ----------
let logN=0,logL=[],workT;
let logNew=0;
function onLog(m){logN=m.n;logL=m.l;logNew=m.new;showLog()}
function showLog(){const b=$("logs");b.textContent="";$("logN").textContent=logN+" "+T("yhteyttä");$("adif").hidden=!logN;$("logNew").hidden=!logNew;$("logDot").hidden=logNew<10;txt($("logNew"),T("{0} yhteyttä on vain Raspberryn kortilla. Paina Lataa ADIF, niin ne jäävät talteen myös tähän laitteeseen.",logNew));if(!logL.length){b.append(el("p","none",T("Loki on tyhjä.")));return}
  for(const r of logL.slice().reverse()){const x=el("div","mem spot"),t=new Date(r.t*1000).toISOString(),d=el("span");d.append(el("strong","",r.call),el("small","",[t.slice(8,10)+"."+t.slice(5,7)+". "+t.slice(11,16)+"Z",r.sent+"/"+r.got,r.note].filter(Boolean).join(" · ")));
    const del=el("button","chip","×");del.setAttribute("aria-label",T("Poistetaanko lokista {0}?",r.call));del.onclick=()=>{if(confirm(T("Poistetaanko lokista {0}?",r.call)))send("qsodel",r.id)};x.append(d,el("b","",(r.hz/1e6).toFixed(3)+" "+(r.mode||"DATA")),del);b.append(x)}}
function worked(){const c=$("qCall").value.trim().toUpperCase();$("qInfo").textContent="";clearTimeout(workT);if(c.length>2)workT=setTimeout(()=>send("worked",c),250)}
function onWorked(m){if(m.call!==$("qCall").value.trim().toUpperCase())return;$("qInfo").textContent=m.n?workedTxt(m):T("Uusi asema")}
function workedTxt(m){const r=m.l[0],d=new Date(r.t*1000),b=band(now());const x=(r.call!==m.call?r.call+" ":"")+(r.hz/1e6).toFixed(3)+" "+(r.mode||"DATA");return T("Tuttu asema, yhteyksiä {0}. Viimeksi {1}, {2}.",m.n,d.toLocaleDateString(P.en?"en-GB":"fi"),x)+(r.note?" "+r.note+".":"")+(b&&!m.b.includes(b[0]+"m")?" "+T("Tällä bandilla uusi!"):"")}
function rst(){const v=isCw()?"599":"59";for(const id of ["qSent","qGot"])if(document.activeElement!==$(id)&&(!$(id).value||$(id)._auto===$(id).value))$(id).value=$(id)._auto=v}
$("qCall").oninput=worked;
$("qForm").onsubmit=e=>{e.preventDefault();send("qso",0,{call:$("qCall").value,sent:$("qSent").value,got:$("qGot").value,note:$("qNote").value})||toast(T("Ei yhteyttä palvelimeen"));document.activeElement.blur()};
function onSaved(m){toast(T("Tallennettu: {0}",m.call));for(const id of ["qCall","qNote","qSent","qGot"])$(id).value="";$("qInfo").textContent="";rst()}
// ---------- versio ----------
let ver=null,renewing=null;
function onVer(m){
  // ohjelma päivittyi: sivukin haetaan uudelleen, ja kuuntelu jatkuu itsestään
  if(ver&&ver.v!==m.v&&!tx){location.reload();return}ver=m;renewing=null;showRenew();
  if(window.LbkApp&&LbkApp.placeName)LbkApp.placeName(m.pi===false?"Tietokone":"Raspberry");$("verTxt").textContent=T("Versio {0}",m.v);$("verNew").hidden=!m.new;if(m.new)$("verHead").textContent=T("Uusi versio {0} saatavilla",m.new);
  // sovelluksen oma versio; selaimessa tämä osa ei näy
  $("haltRow").hidden=m.pi===false;const has=window.LbkApp?LbkApp.version():"",app=has&&m.app&&newer(m.app.v,has);$("appNew").hidden=!app;$("verDot").hidden=$("appDot").hidden=!m.new&&!app;
  if(has)$("verTxt").textContent+=" · "+T("Sovellus {0}",has);if(app){$("appHead").textContent=T("Sovelluksen uusi versio {0} saatavilla",m.app.v);$("appGet").href=m.app.u}}
function newer(a,b){a=a.split(".").map(Number);b=b.split(".").map(Number);for(let i=0;i<Math.max(a.length,b.length);i++)if((a[i]||0)!==(b[i]||0))return(a[i]||0)>(b[i]||0);return false}
function showRenew(){const m=ver,bad=!!m.back&&m.back===m.new;$("verGo").hidden=!m.can||bad;$("verCmd").hidden=m.can&&!bad;$("verBad").hidden=!bad;if(bad)txt($("verBad"),T("Versio {0} ei käynnistynyt tässä laitteessa, joten vanha palautettiin.",m.back));
  $("renewBtn").disabled=!!renewing;txt($("renewTxt"),T({load:"Ladataan uutta versiota…",try:"Kokeillaan uutta versiota…",boot:"Ohjelma käynnistyy uudelleen. Sivu palaa itsestään."}[renewing]||"Kestää pari minuuttia. Asetukset ja PIN säilyvät."))}
$("renewBtn").onclick=()=>{if(tx||st.tx){toast(T("Vapauta PTT ensin"));return}if(ver&&ver.new&&confirm(T("Päivitetäänkö ohjelma versioon {0}? Radio on hetken poissa käytöstä.",ver.new)))send("renew",ver.new)};
const onExtra={renew:m=>{renewing=m.s;if(ver)showRenew()},ver:onVer,msgs:m=>{msgs=m;showMsgs()},msg:onMsg,dx:onDx,log:onLog,worked:onWorked,saved:onSaved};

// ---------- CW-lukija: Raspberry kirjoittaa kuullun sähkötyksen tekstinä ----------
let rdText="";
function showRead(){const on=P.read!==false;$("rdOn").classList.toggle("on",on);$("rdTxt").hidden=$("rdW").hidden=$("rdClr").hidden=!on}
onExtra.rd=m=>{const b=$("rdTxt");for(const c of m.t)rdText=c==="\b"?rdText.slice(0,-1):c===" "&&/ $/.test(rdText)?rdText:rdText+c;rdText=rdText.slice(-2000);txt(b,rdText);b.scrollTop=b.scrollHeight;txt($("rdW"),(m.w||"–")+" WPM")};
$("rdOn").onclick=()=>{P.read=P.read===false;keep();send("read",P.read);showRead()};
$("rdClr").onclick=()=>{rdText="";txt($("rdTxt"),"");txt($("rdW"),"")};
showRead();
