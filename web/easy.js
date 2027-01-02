"use strict";
// Karvalakkimalli: iso taajuus ja vähän isoja nappeja, heikkonäköiselle ja autoon. Toimii pystyssä ja vaakassa.
// PTT ja CW-näppäimet ovat sivun omat, siirrettyinä tänne, joten suojat ovat samat kuin muissa näkymissä.
let easySet,easySplit;
{const root=document.documentElement,B=(cls,s,act)=>{const b=el("button",cls,s);if(act)b.onclick=act;return b},free=()=>own&&st.link&&!tx&&!st.tx&&!onPhone;
  const box=el("div");box.id="easy";box.hidden=true;
  const top=el("div","eTop"),mode=el("b"),state=el("span"),leaveB=B("viewBtn",T("Valikko"));
  // Bluetooth-mikrofonin PTT-painike (Inrico): väri kertoo yhteyden. Auki olevaa yhteyttä ei katkaista vahingossa
  const bt=B("eBt","",()=>{if(tx||st.tx)return;send("cwlog","mikki: "+(window.LbkApp?"sovellus "+LbkApp.version()+", johto"+(LbkApp.cords?LbkApp.cords()||" tyhja":"?")+", mikrofoni "+(LbkApp.plugged?LbkApp.plugged():"?"):"selain"));if(wirePlugged()){$("wireBtn").click();return}
    if(window.LbkApp&&LbkApp.corded&&LbkApp.corded()===true){toast(T("Puhelin ei löydä johdosta mikrofonia. Irrota se ja kytke uudelleen, tai kokeile toista adapteria."));return}if(btState()===2&&!confirm(T("Katkaistaanko Bluetooth-mikrofonin yhteys?")))return;$("btSpp").click()});let btWas=btState();bt.append(el("i"),el("span","",T("Mikki")));
  top.append(mode,state,bt,leaveB);state.setAttribute("role","status");
  const openB=()=>{if(free())bands.hidden=false},freq=B("eFreq","",openB),bandB=B("eBand","",openB),bandT=el("b"),met=el("div","eMet"),bar=el("i"),val=el("b"),track=el("div");track.append(bar);met.append(track,val);
  // pohjassa pidetty nuoli virittää jatkuvasti; lähetys, puhelu tai sormen nosto lopettaa
  const arrow=(n,s,name)=>{const b=B("eArr",s);b.setAttribute("aria-label",T(name));let t;const stop=()=>clearTimeout(t),one=()=>{if(free()){if(scan.on)send("scan",false);turn(n)}else stop()};
    b.onpointerdown=e=>{e.preventDefault();try{b.setPointerCapture(e.pointerId)}catch(_){}stop();const go=()=>{t=setTimeout(go,120);one()};t=setTimeout(go,450);one()};
    for(const x of ["pointerup","pointercancel","lostpointercapture"])b.addEventListener(x,stop);addEventListener("blur",stop);b.onclick=e=>{if(!e.detail)one()};b.oncontextmenu=e=>e.preventDefault();return b};
  bandB.append(el("small","",T("Bandi")),bandT);const arrows=el("div","eRow");arrows.append(arrow(-1,"◀","Taajuus alas"),bandB,B("eMemB",T("Muistit"),()=>openM()),arrow(1,"▶","Taajuus ylös"));
  const modes=el("div","eRow");for(const m of ["LSB","USB","CW","FM"])modes.append(B("",m,()=>{if(free())send("mode",m,{data:false})}));
  const STEPS=[100,1000,5000,10000,12500],step=B("","",()=>{P.step=STEPS[(STEPS.indexOf(P.step)+1)%STEPS.length];keep();show()});
  // viritin lähettää kantoaaltoa: siksi sitä pidetään sekunti pohjassa, eikä lyhyt osuma tee mitään
  const tun=B("eTun");tun.append(el("span","",T("Viritin")));let tunT,tunOk=false;const tunStop=()=>{clearTimeout(tunT);tun.classList.remove("hold")};
  tun.onpointerdown=e=>{e.preventDefault();tunOk=false;if(!free())return;try{tun.setPointerCapture(e.pointerId)}catch(_){}tunStop();tun.classList.add("hold");tunT=setTimeout(()=>{tunStop();tunOk=true;if(free()&&send("tuner",2)){if(navigator.vibrate)navigator.vibrate(40);toast(T("Viritin virittää antennia"))}},1000)};
  tun.addEventListener("pointerup",()=>{if(!tunOk&&free())toast(T("Pidä Viritin-nappia sekunti pohjassa. Radio lähettää virityksen ajan."));tunStop()});for(const x of ["pointercancel","lostpointercapture"])tun.addEventListener(x,tunStop);addEventListener("blur",tunStop);tun.oncontextmenu=e=>e.preventDefault();
  const two=el("div","eRow");// mikrofonin taustamelu: sama valinta kuin Säädöissä, autoon vahva
  const hushB=B("eHush","",()=>{if(!tx)$("hush").click()}),hushT=el("b");hushB.append(el("small","",T("Tausta-melunpoisto").replace("a-m","a\u00adm")),hushT);two.append(step,tun,hushB);
  // ääni ja squelch käyttävät sivun omia liukusäätimiä
  const level=(name,input,d)=>{const r=el("div","eLv"),t=el("b"),go=n=>{const i=input(),v=Math.max(+i.min,Math.min(+i.max,+i.value+n));if(v!==+i.value){i.value=v;i.dispatchEvent(new Event("input",{bubbles:true}))}r._draw()};
    const a=B("","−",()=>go(-d)),b=B("","+",()=>go(d));a.setAttribute("aria-label",T(name)+" −");b.setAttribute("aria-label",T(name)+" +");r.append(a,t,b);r._draw=()=>txt(t,T(name)+" "+input().value+(name==="Teho"?"\u00a0%":""));return r};
  const vol=level("Ääni",()=>$("vol"),10),sql=level("Squelch",()=>levels.find(d=>d._k==="sql").querySelector("input"),5),tone=B("eTone","1750",()=>{if(own&&st.link&&!onPhone)$("tone").click()}),pow=level("Teho",()=>levels.find(d=>d._k==="power").querySelector("input"),5);
  sql.classList.add("eSq");tone.setAttribute("aria-label",T("1750 Hz toistimen avaus"));sql.append(tone);       // vain FM:llä, kuten koko rivi
  const spd=el("div","eLv"),spdT=el("b"),spdA=B("","−",()=>wpm(-1)),spdB=B("","+",()=>wpm(1));spdA.setAttribute("aria-label",T("Hitaammin"));spdB.setAttribute("aria-label",T("Nopeammin"));spd.append(spdA,spdT,spdB);
  // yksi iso nappi: ensin radio käyttöön, sitten kuuntelu, sen jälkeen paikalla on PTT
  const air=el("div","eAir"),big=B("eBig","",()=>{if(onPhone||!ws||ws.readyState!==1)return;if(!own){$("takeBtn").click();listen()}else if(!st.link)send("radio",true);else if(!listening)listen()});
  // sama PTT-lukitus kuin Säädöissä: napautus aloittaa ja toinen lopettaa
  const lockB=B("eLock","",()=>{if(!tx)$("lockBtn").click()}),lockT=el("b");lockB.append(el("span","",T("PTT-lukko")),lockT);
  const side=el("div","eSide"),naviB=B("eNavi",T("Navi"),()=>{if(tx||st.tx)return;if(halfOn)naviFull();else if(free()&&naviGo)naviGo()});let halfOn=false;naviB.hidden=!window.naviGo;const mapB=B("eNavi",T("Iso kartta"),()=>naviMap());mapB.hidden=true;side.append(naviB,mapB,lockB);air.append(big,side);
  const L=el("div","eL"),R=el("div","eR");L.append(top,freq,met,arrows,modes);const duo=el("div","eDuo");duo.append(vol,pow);R.append(two,duo,sql,spd,air);
  const bands=el("div","eBands");bands.hidden=true;for(const b of BANDS)bands.append(B("",b[0]+" m",()=>{bands.hidden=true;if(free())goBand(b)}));bands.append(B("eBack",T("Takaisin"),()=>{bands.hidden=true}));
  // split valikosta: lähetystaajuus isoilla napeilla, toistimen erotus yhdellä
  const spBox=el("div","eMems eSplit"),spT=el("b"),spG=el("div","eSpG");spBox.hidden=true;
  const spGo=f=>()=>{if(!free()||!st.freq)return;const was=!!st.split;if(!was)send("split",true);f(was&&st.tx_freq||now())},spTx=hz=>{send("txfreq",hz);st.tx_freq=hz;drawS()};
  spG.append(B("",T("Toistin −600 kHz"),spGo(()=>spTx(now()-600000))),B("",T("Sama taajuus"),spGo(()=>spTx(now()))));for(const k of [-5,5,-1,1])spG.append(B("",(k<0?"−":"+")+Math.abs(k)+" kHz",spGo(t=>{const hz=t+k*1000;if(Math.abs(hz-now())<=1e6)spTx(hz)})));
  const spOff=B("",T("Split pois"),()=>{if(free()){if(st.split)send("split",false);spBox.hidden=true}}),spF=el("div","eRow");spF.append(B("eBack",T("Valmis"),()=>{spBox.hidden=true}),spOff);spBox.append(spT,spG,spF);
  const mhz3=f=>{const s=String(f).padStart(7,"0");return s.slice(0,-6)+"."+s.slice(-6,-3)+","+s.slice(-3,-2)};
  function drawS(){if(spBox.hidden)return;txt(spT,st.split&&st.tx_freq?T("Lähetys {0}",mhz3(st.tx_freq)):T("Split on pois"));spOff.disabled=!st.split}
  easySplit=()=>{if(!free()){toast(T("Ota ensin radio käyttöön"));return}spBox.hidden=false;drawS()};
  // radion muistit isoina nappeina; haetaan radiosta itse, jos niitä ei ole vielä haettu
  const memBox=el("div","eMems"),memL=el("div","eMemL"),memF=el("div","eRow");memBox.hidden=true;let askedM=0;
  function openM(){if(!free())return;if(scan.on)send("scan",false);if(!mems.size){askedM=Date.now();send("mems")}memBox.hidden=false;drawM()}
  function drawM(){if(memBox.hidden)return;memL.replaceChildren();const l=[...mems.values()].filter(m=>!m.empty).sort((a,b)=>a.ch-b.ch);
    if(!l.length)memL.append(el("p","",T(mems.size&&Date.now()-askedM>8000?"Muistit ovat tyhjiä.":"Haetaan muistit radiosta")));
    for(const m of l){const b=B("","",()=>{memBox.hidden=true;if(free())send("recall",m.ch)});b.append(el("small","",m.ch+" · "+(m.name||m.mode)),el("b","",(m.freq/1e6).toFixed(3).replace(".",",")));memL.append(b)}}
  memF.append(B("eBack",T("Takaisin"),()=>{memBox.hidden=true}),B("",T("Tallenna"),()=>{if(free())$("memSave").click()}),B("",T("Hae uudelleen"),()=>{if(free()){askedM=Date.now();send("mems");toast(T("Haetaan muistit radiosta"))}}));
  memBox.append(memL,memF);{const f=showMem;showMem=()=>{f();setTimeout(drawM,0)}}
  box.append(L,R,bands,memBox,spBox);$("app").prepend(box);
  const moved=[$("ptt"),$("keys")],marks=moved.map(()=>document.createComment(""));let on=false,asked=null;
  function enter(){if(on||root.classList.contains("rig"))return;on=true;root.classList.add("easy");moved.forEach((e,i)=>{e.before(marks[i]);air.append(e)});box.hidden=false;if(scan.on)send("scan",false)}
  function leave(){if(!on)return;on=false;root.classList.remove("easy");moved.forEach((e,i)=>marks[i].replaceWith(e));box.hidden=true;bands.hidden=memBox.hidden=spBox.hidden=true}
  // napin siirto katkaisisi painalluksen seurannan, joten lähetys lopetetaan ensin
  function set(v){if(tx||st.tx)return;unkey();cwEnd();if(typing||P.big)typeLeave();if(document.activeElement)document.activeElement.blur();P.easy=v;keep();if(!v)leave();dispatchEvent(new Event("resize"));if(v)enter();show()}
  function draw(){if(!on)return;const s=String(now()).padStart(7,"0"),live=ws&&ws.readyState===1,air1=tx||st.tx||playing!==null,
      need=!live?"Ei yhteyttä":onPhone?"Puhelu kesken":!own?(busy?"Ota silti":"Ota radio käyttöön"):!st.link?"Radio päälle":!listening?"Kuuntele":"";
    txt(mode,(st.mode||"–")+(st.data?"-D":""));txt(state,T(!live?"Ei yhteyttä":onPhone?"Puhelu":!own?"Radio vapaana":!st.link?"Ei vastaa":air1?"Lähetys":isCw()&&P.train?"Harjoittelu":listening?"Kuuntelu":"Hiljaa"));
    // split päällä: lähetystaajuus näkyy aina, ettei se jää vahingossa päälle
    const sp=own&&st.link&&st.split&&st.tx_freq&&!onPhone;state.classList.toggle("sp",!!sp);if(sp)txt(state,"TX "+mhz3(st.tx_freq));drawS();
    txt(freq,st.freq?s.slice(0,-6)+"."+s.slice(-6,-3)+","+s.slice(-3,-2):"–");freq.setAttribute("aria-label",T("Taajuus {0}. Vaihda bandi.",freq.textContent));
    bar.style.width=Math.min(100,(st.tx?(st.po||0)/213:(st.s||0)/241)*100)+"%";txt(val,st.link?(st.tx?watts(st.po||0)+" W":sTxt(st.s||0)):"–");
    for(const b of modes.children){const y=b.textContent===st.mode;b.classList.toggle("on",y);b.setAttribute("aria-pressed",y)}
    txt(step,P.step<1000?P.step+" Hz":(P.step/1000).toLocaleString(P.en?"en":"fi")+" kHz");vol._draw();pow._draw();sql._draw();const bd=band(now());txt(bandT,bd?bd[0]+" m":"–");for(const b of bands.children)b.classList.toggle("on",!!bd&&b.textContent===bd[0]+" m");txt(lockT,T(P.lock?"päällä":"pois"));lockB.classList.toggle("on",!!P.lock);lockB.setAttribute("aria-pressed",!!P.lock);lockB.hidden=isCw()||halfOn&&!P.lock;side.hidden=lockB.hidden&&naviB.hidden;const bs=btState(),wi=wireOn();bt.className="eBt b"+(wi?2:bs);bt.setAttribute("aria-label",wi?T("Langallinen PTT"):T(["Bluetooth-mikrofoni: ei käytössä","Bluetooth-mikrofoni: yhdistetään","Bluetooth-mikrofoni: yhdistetty"][bs]));if(bs!==btWas){btWas=bs;if(!air1&&!wi)toast(bt.getAttribute("aria-label"))}txt(hushT,T(["pois","tavallinen","vahva"][P.hush]));hushB.classList.toggle("on",P.hush===2);hushB.hidden=isCw();sql.hidden=st.mode!=="FM";spd.hidden=!isCw();txt(spdT,(st.wpm||"–")+" WPM");
    box.classList.toggle("tx",!!air1);
    // jaettu näyttö: vain tärkeimmät napit. Näkymä ei vaihdu kesken lähetyksen
    if(!air1&&halfOn!==!!window.naviSplit){halfOn=!!window.naviSplit;root.classList.toggle("half",halfOn);txt(naviB,T(halfOn?"Iso radio":"Navi"))}mapB.hidden=!halfOn||!window.naviMap;box.classList.toggle("off",!free());txt(big,T(need||"–"));big.hidden=!need;big.classList.toggle("dim",!live||onPhone);
    // PTT tulee juuri painetun napin paikalle: lyhyt tauko, jottei toinen napautus lähetä vahingossa
    if(asked!==need){const was=asked;asked=need;if(was&&!need){air.classList.add("wait");setTimeout(()=>air.classList.remove("wait"),1000)}}air.classList.toggle("need",!!need)}
  {const f=show;show=()=>{f();draw()}}{const f=showTx;showTx=()=>{f();if(tx)bands.hidden=memBox.hidden=spBox.hidden=true;draw()}}
  setInterval(()=>{if(on&&!document.hidden)draw()},120);
  easySet=set;
  if(P.easy){dispatchEvent(new Event("resize"));enter()}show()}
