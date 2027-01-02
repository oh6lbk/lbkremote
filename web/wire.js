"use strict";
// Langallinen mikrofoni puhelimen kuulokeliitännässä tai sovittimella latausliitännässä ("USB audio"), vain LBKREMOTE-sovelluksessa. Sen PTT näkyy puhelimelle kuulokkeiden
// nappina. Osassa malleista nappi oikosulkee mikrofonin painettuna, tai se antaa vain lyhyen pulssin: niille on napautustapa.
globalThis.wireOn=()=>false;globalThis.wirePlugged=()=>false;
if(window.LbkApp&&LbkApp.setWire){
  const WIRED=/wired|usb/i,MODES=["","hold","tap"],NAME={"":"pois","hold":"pidä pohjassa","tap":"napautus"},b=$("wireBtn");let mine=false,at=0,short=0,findT,logged=0;
  const draw=()=>{txt(b,T("Langallinen PTT")+": "+T(NAME[P.wire||""]));b.classList.toggle("on",!!P.wire)};
  // mikrofoni tulee puhelimen luetteloon vasta hetken päästä kytkemisestä
  const find=async n=>{clearTimeout(findT);if(!P.wire||!LbkApp.plugged())return;const l=await micList().catch(()=>[]),w=l.find(d=>WIRED.test(d.label));
    if(!n&&!w)send("cwlog","johto: mikrofonia ei luettelossa: "+l.map(d=>d.label).join(", "));
    if(w&&!tx){if(P.mic!==w.label){P.mic=w.label;keep()}micTry=0;checkMic().catch(()=>{});return}if(n)findT=setTimeout(()=>find(n-1),1000)};
  wireOn=()=>!!P.wire&&LbkApp.plugged();wirePlugged=()=>LbkApp.plugged();
  b.hidden=false;b.onclick=()=>{if(tx||st.tx)return;const m=MODES[(MODES.indexOf(P.wire||"")+1)%3];P.wire=m;keep();LbkApp.setWire(!!m);short=0;draw();
    if(m)find(5);else if(WIRED.test(P.mic||"")){delete P.mic;keep()}
    const hold=m==="hold";toast(T(hold?"Langallinen PTT: lähettää, kun pidät nappia pohjassa":m?"Langallinen PTT: painallus aloittaa lähetyksen ja toinen lopettaa":"Langallinen PTT: pois"))};
  window.appWire=(down,name)=>{if(!P.wire)return;if(name&&logged++<60)send("cwlog","johto "+name+(down?" alas":" ylos "+(Date.now()-at)+" ms"));
    if(down){at=Date.now();if(document.hidden)return;if(P.wire==="tap"&&!window.naviOn){tap();mine=tx;return}if(!tx||tailT){key();mine=tx}return}
    if(P.wire==="tap"||!mine)return;mine=false;release();
    // hyvin lyhyet painallukset: mikrofoni antaa vain pulssin, vaikka nappia pidetään pohjassa
    if(Date.now()-at<250&&++short===2)toast(T("Jos lähetys katkeaa heti, vaihda tavaksi napautus: paina Mikki"))};
  window.appPlug=on=>{send("cwlog","johto mikrofoni "+(on?"kytketty":"irti"));if(on)find(5);else if(mine&&tx){mine=false;unkey()}show()};
  LbkApp.setWire(!!P.wire);draw();find(5)}
