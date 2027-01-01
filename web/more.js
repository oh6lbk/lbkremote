"use strict";
// Selaus, kuuntelun nauhoitus ja CW-harjoittelu. Käyttää app.js:n ja extra.js:n apuja.

// ---------- selaus: palvelin kuuntelee kohdat läpi, sivu vain näyttää tilan ----------
let scan={on:false,hold:false};
const FMAREA=[[26965e3,27405e3,1e4],[29510e3,29690e3,1e4],[51210e3,51990e3,1e4],[70e6,70500e3,12500]];   // FM-kanavat bandin sisällä
function scanArea(){const f=now(),b=band(f);if(!b)return null;const fm=st.mode==="FM"&&FMAREA.find(a=>a[0]>=b[3]&&a[1]<=b[4]);
  return fm?{lo:fm[0],hi:fm[1],step:fm[2]}:{lo:b[3],hi:b[4],step:isCw()?500:st.mode==="AM"?5000:1000}}
function scanGo(mem){if(scan.on){send("scan",false);return}if(!own||!st.link||tx||playing!==null)return;
  const a=mem?{mem:true}:scanArea();if(!a){toast(T("Valitse ensin bandi, jota selataan"));return}send("scan",true,a)}
$("scanBand").onclick=()=>scanGo(false);$("scanMem").onclick=()=>scanGo(true);$("scanStop").onclick=()=>send("scan",false);$("scanSkip").onclick=()=>send("skip");
function showScan(){$("scanBar").hidden=!scan.on;$("scanSkip").hidden=!scan.hold;txt($("scanTxt"),T(scan.hold?"Asema löytyi":"Selataan…"));$("scanBar").classList.toggle("hit",scan.hold)}
onExtra.scan=m=>{scan=m;showScan();if(!m.on)show()};

// ---------- puheen taso FM:llä: radio ei hillitse sitä itse, joten liian voimakas puhe särkyy ----------
let fmT,fmAt=0;
$("fmLv").oninput=e=>{fmAt=Date.now();txt($("fmTxt"),e.target.value);clearTimeout(fmT);fmT=setTimeout(()=>send("fmlevel",+$("fmLv").value),120)};
onExtra.fml=m=>{if(Date.now()-fmAt>900){$("fmLv").value=m.v;txt($("fmTxt"),String(m.v))}};
setInterval(()=>{$("fmRow").hidden=st.mode!=="FM"},300);

// ---------- nauhoitus: palvelin nauhoittaa, ja mukaan tulevat myös jo kuullut 30 sekuntia ----------
let keeps=[],tape=null,allKeeps=false;
let tapeOn=0;     // nauhoituksen alkuhetki tämän laitteen kellossa, 0 = ei käynnissä
const dur=s=>{const h=Math.floor(s/3600),m=Math.floor(s/60)%60,x=String(Math.floor(s%60)).padStart(2,"0");return h?h+":"+String(m).padStart(2,"0")+":"+x:m+":"+x};
$("keepBtn").onclick=$("keepQuick").onclick=()=>send("keep",!tapeOn);
function showTape(){txt($("tapeTxt"),tapeOn?dur((Date.now()-tapeOn)/1000):"REC");txt($("keepBtn"),T(tapeOn?"Lopeta nauhoitus":"Nauhoita"));$("keepQuick").setAttribute("aria-label",T(tapeOn?"Lopeta nauhoitus":"Nauhoita"));for(const id of ["keepBtn","keepQuick"])$(id).classList.toggle("on",!!tapeOn)}
setInterval(()=>{if(tapeOn)showTape()},500);
onExtra.tape=m=>{const was=tapeOn;tapeOn=m.on?Date.now()-m.s*1000:0;if(tapeOn&&!was&&m.s<40)toast(T("Nauhoitus alkoi. Mukana ovat myös edelliset {0} s.",m.s));showTape()};
onExtra.kept=m=>toast((m.why==="pituus"?T("Enimmäispituus 2 tuntia tuli täyteen.")+" ":m.why==="tila"?T("Muistikortti on melkein täynnä.")+" ":"")+T("Nauhoitus tallennettu: {0}. Kuuntele välilehdellä Loki.",dur(m.s)));
onExtra.keeps=m=>{keeps=m.l;if(tape&&!keeps.some(k=>k.id===tape.id))tapeStop();showKeeps()};
function tapeStop(){if(!tape)return;const a=tape.a;tape=null;a.onended=a.onerror=null;a.pause();if(!tx)$("rx").muted=false;showKeeps()}
const tapeUrl=k=>"/nauha/"+k.id+"."+(k.x||"wav");
function tapePlay(k){const id=k.id;if(tape&&tape.id===id){tapeStop();return}tapeStop();if(tx||playing!==null||recording!==null)return;const a=new Audio(tapeUrl(k));a.volume=$("rx").volume;tape={id,a};a.onended=tapeStop;a.onerror=()=>{tapeStop();toast(T("Nauhoitusta ei voitu toistaa"))};
  $("rx").muted=true;a.play().catch(()=>{if(tape&&tape.a===a)a.onerror()});showKeeps()}
function showKeeps(){const b=$("keeps");b.textContent="";if(!keeps.length){b.append(el("p","none",T("Kuulitko jotain kiinnostavaa? Paina Nauhoita. Mukaan tulevat myös edelliset 30 sekuntia.")));return}
  for(const k of keeps.slice(allKeeps?0:-3).reverse()){const x=el("div","mem spot keep"),t=new Date(k.id*1000).toISOString(),on=tape&&tape.id===k.id,p=el("button","chip"+(on?" on":""),on?"■":"▶"),d=el("span"),g=el("a","chip","↓"),r=el("button","chip","×");
    p.setAttribute("aria-label",T(on?"Lopeta":"Toista"));p.onclick=()=>tapePlay(k);
    d.append(el("strong","",(k.hz/1e6).toFixed(3)+" "+k.mode),el("small","",t.slice(8,10)+"."+t.slice(5,7)+". "+t.slice(11,16)+"Z · "+dur(k.s)));
    g.href=tapeUrl(k)+"?lataa";g.setAttribute("download","");g.setAttribute("aria-label",T("Lataa"));
    r.setAttribute("aria-label",T("Poista"));r.onclick=()=>{if(confirm(T("Poistetaanko nauhoitus?")))send("keepdel",k.id)};x.append(p,d,g,r);b.append(x);
    if(on){const a=tape.a,q=el("input","seek");q.type="range";q.min=0;q.max=k.s;q.step=1;q.value=a.currentTime;q.setAttribute("aria-label",T("Kohta nauhoituksessa"));let drag=false;     // kelaus
      q.oninput=()=>{drag=true};q.onchange=()=>{drag=false;a.currentTime=Math.min(+q.value,Math.max(0,k.s-1))};a.ontimeupdate=()=>{if(!drag)q.value=a.currentTime};b.append(q)}}
  if(keeps.length>3){const m=el("button","chip",allKeeps?T("Näytä vain uusimmat"):T("Näytä kaikki {0}",keeps.length));m.onclick=()=>{allKeeps=!allKeeps;showKeeps()};const h=el("div","head");h.append(el("span","none",T("Nauhoitukset säilyvät, kunnes poistat ne.")),m);b.append(h)}}
showKeeps();showTape();

// ---------- CW-harjoittelu: avain toimii ja teksti näkyy, mutta mitään ei lähetetä ----------
function showTrain(){$("train").classList.toggle("on",!!P.train);document.querySelector("footer").classList.toggle("train",!!P.train);$("cwOut").dataset.empty=T(P.train?"Ei lähetä":"")}
$("train").onclick=()=>{cwEnd();msgStop();P.train=!P.train;keep();cwText="";txt($("cwOut"),"");showTrain();toast(T(P.train?"Harjoittelu: avain ei lähetä mitään":"Harjoittelu loppui: avain lähettää taas"))};
showTrain();showLock();

// ---------- Raspberryn sammutus ja uudelleenkäynnistys ----------
onExtra.halt=m=>{halted=m.how;boots=halted==="boot";if(halted)hangup();showOwn()};
// sammutus vaatii kirjoitetun sanan: Raspberryä ei saa takaisin päälle etänä, joten vahinkopainallus ei saa riittää
$("haltBtn").onclick=()=>{const v=prompt(T("Et saa Raspberryä päälle etänä: jonkun pitää käydä kytkemässä virta uudelleen. Radio jää päälle. Jos olet varma, kirjoita SAMMUTA"));if(v===null)return;if(v.trim().toUpperCase()===T("SAMMUTA"))send("halt","off");else toast(T("Raspberryä ei sammutettu"))};
$("bootBtn").onclick=()=>{if(confirm(T("Käynnistetäänkö Raspberry uudelleen? Kaikkien yhteys katkeaa pariksi minuutiksi.")))send("halt","boot")};

// ---------- Windows: äänikortin valinta, esim. kohinanpoisto-ohjelman kautta ----------
onExtra.cards=m=>{radioPc=["localhost","127.0.0.1"].includes(location.hostname);$("cards").hidden=false;if(radioPc&&isRadio(micName()))swapMic();$("hotRow").hidden=!m.hot;
  for(const [id,k] of [["cardIn","audio_in"],["cardOut","audio_out"]]){const s=$(id),c=m[k];s.textContent="";const add=(v,t)=>{const o=el("option","",t);o.value=v;s.append(o)};add("",T("Radion oma äänikortti"));
    if(c.now&&!c.l.includes(c.now))add(c.now,c.now+" – "+T("ei löydy"));for(const n of c.l)add(n,n);s.value=c.now;s.onchange=()=>send("card",{key:k,name:s.value})}};
$("coolBtn").onclick=()=>send("cool");
