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

// ---------- nauhoitus: palvelin muistaa viimeiset 30 sekuntia ----------
let keeps=[],tape=null,allKeeps=false;
$("keepBtn").onclick=$("keepQuick").onclick=()=>send("keep");
onExtra.kept=m=>toast(T("Tallennettu: viimeiset {0} s. Kuuntele välilehdellä Loki.",m.s));
onExtra.keeps=m=>{keeps=m.l;if(tape&&!keeps.some(k=>k.id===tape.id))tapeStop();showKeeps()};
function tapeStop(){if(!tape)return;const a=tape.a;tape=null;a.onended=a.onerror=null;a.pause();if(!tx)$("rx").muted=false;showKeeps()}
function tapePlay(id){if(tape&&tape.id===id){tapeStop();return}tapeStop();if(tx||playing!==null||recording!==null)return;const a=new Audio("/nauha/"+id+".wav");a.volume=$("rx").volume;tape={id,a};a.onended=tapeStop;a.onerror=()=>{tapeStop();toast(T("Nauhoitusta ei voitu toistaa"))};
  $("rx").muted=true;a.play().catch(()=>{if(tape&&tape.a===a)a.onerror()});showKeeps()}
function showKeeps(){const b=$("keeps");b.textContent="";if(!keeps.length){b.append(el("p","none",T("Kuulitko jotain tärkeää? Paina nappia, niin viimeiset 30 sekuntia jäävät talteen.")));return}
  for(const k of keeps.slice(allKeeps?0:-3).reverse()){const x=el("div","mem spot keep"),t=new Date(k.id*1000).toISOString(),on=tape&&tape.id===k.id,p=el("button","chip"+(on?" on":""),on?"■":"▶"),d=el("span"),g=el("a","chip","↓"),r=el("button","chip","×");
    p.setAttribute("aria-label",T(on?"Lopeta":"Toista"));p.onclick=()=>tapePlay(k.id);
    d.append(el("strong","",(k.hz/1e6).toFixed(3)+" "+k.mode),el("small","",t.slice(8,10)+"."+t.slice(5,7)+". "+t.slice(11,16)+"Z · "+k.s+" s"));
    g.href="/nauha/"+k.id+".wav?lataa";g.setAttribute("download","");g.setAttribute("aria-label",T("Lataa"));
    r.setAttribute("aria-label",T("Poista"));r.onclick=()=>{if(confirm(T("Poistetaanko nauhoitus?")))send("keepdel",k.id)};x.append(p,d,g,r);b.append(x)}
  if(keeps.length>3){const m=el("button","chip",allKeeps?T("Näytä vain uusimmat"):T("Näytä kaikki {0}",keeps.length));m.onclick=()=>{allKeeps=!allKeeps;showKeeps()};const h=el("div","head");h.append(el("span","none",T("Uusimmat 20 säilyvät.")),m);b.append(h)}}
showKeeps();

// ---------- CW-harjoittelu: avain toimii ja teksti näkyy, mutta mitään ei lähetetä ----------
function showTrain(){$("train").classList.toggle("on",!!P.train);document.querySelector("footer").classList.toggle("train",!!P.train);$("cwOut").dataset.empty=T(P.train?"Ei lähetä":"")}
$("train").onclick=()=>{cwEnd();msgStop();P.train=!P.train;keep();cwText="";txt($("cwOut"),"");showTrain();toast(T(P.train?"Harjoittelu: avain ei lähetä mitään":"Harjoittelu loppui: avain lähettää taas"))};
showTrain();showLock();

// ---------- Raspberryn sammutus ja uudelleenkäynnistys ----------
onExtra.halt=m=>{halted=m.how;boots=halted==="boot";if(halted)hangup();showOwn()};
// sammutus vaatii kirjoitetun sanan: Raspberryä ei saa takaisin päälle etänä, joten vahinkopainallus ei saa riittää
$("haltBtn").onclick=()=>{const v=prompt(T("Et saa Raspberryä päälle etänä: jonkun pitää käydä kytkemässä virta uudelleen. Radio jää päälle. Jos olet varma, kirjoita SAMMUTA"));if(v===null)return;if(v.trim().toUpperCase()===T("SAMMUTA"))send("halt","off");else toast(T("Raspberryä ei sammutettu"))};
$("bootBtn").onclick=()=>{if(confirm(T("Käynnistetäänkö Raspberry uudelleen? Kaikkien yhteys katkeaa pariksi minuutiksi.")))send("halt","boot")};
