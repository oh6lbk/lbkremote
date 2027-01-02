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
  b.hidden=false;b.onclick=()=>{if(tx||st.tx)return;const m=MODES[(MODES.indexOf(P.wire||"")+1)%3];P.wire=m;keep();LbkApp.setWire(!!m);short=0;mine=false;draw();
    if(m)find(5);else if(WIRED.test(P.mic||"")){delete P.mic;keep()}
    const hold=m==="hold";toast(T(hold?"Langallinen PTT: lähettää, kun pidät nappia pohjassa":m?"Langallinen PTT: painallus aloittaa lähetyksen ja toinen lopettaa":"Langallinen PTT: pois"))};
  // Pulssi: ensimmäinen aloittaa, seuraava lopettaa. Jos mikrofoni antaa pulssin sekä painettaessa että päästettäessä, lähetys kestää
  // juuri niin kauan kuin nappi on pohjassa. Jos lähetys loppui muusta syystä tai ei alkanut, seuraava pulssi voi olla napin
  // päästäminen: se ei saa aloittaa uutta lähetystä.
  const pulse=()=>{if(mine&&!tx){mine=false;toast(T("Lähetys oli jo loppunut. Paina PTT uudelleen."));return}
    if(tx){mine=false;unkey()}else{key();mine=true}};
  window.appWire=(down,name)=>{if(!P.wire)return;const now=Date.now();if(name&&logged++<200)send("cwlog","johto "+name+(down?" alas, edellisestä "+(at?now-at:0)+" ms":" ylos "+(now-at)+" ms"));
    if(down){const gap=now-at;at=now;if(document.hidden)return;if(P.wire==="tap"){if(gap>80)pulse();return}if(!tx||tailT){key();mine=tx}return}
    if(P.wire==="tap")return;
    // kukaan ei paina nappia näin lyhyesti: mikrofoni antaa vain pulssin, vaikka nappia pidetään pohjassa
    if(name)short=now-at<40?short+1:0;
    if(mine){mine=false;release()}
    if(short>=2){short=0;P.wire="tap";keep();draw();toast(T("Mikrofonin PTT antaa vain pulssin: ensimmäinen aloittaa lähetyksen ja seuraava lopettaa"))}};
  window.appPlug=on=>{send("cwlog","johto mikrofoni "+(on?"kytketty":"irti"));if(on)find(5);else{if(mine&&tx)unkey();mine=false}show()};
  LbkApp.setWire(!!P.wire);draw();find(5)}
