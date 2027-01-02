"use strict";
// Lähetyksen merkkiääni puhelimesta tai tietokoneesta: alkoi, loppui, katkesi ja 20 s ennen aikarajaa. Kuuluu vain käyttäjälle:
// aloitusääni ehtii loppua ennen kuin mikrofoni aukeaa (350 ms, app.js key), ja varoituksen ajaksi mikrofoni suljetaan.
{let c=null,was=false,warnT,backT,live=[];const MIC_OPENS=.35,WARN_MS=160000;
  const on=()=>P.beep!==false,ready=()=>{try{if(!c)c=new AudioContext({latencyHint:"interactive"});if(c.state==="suspended")c.resume().catch(()=>{});return c}catch(_){return null}};
  const late=()=>(c.outputLatency||0)+(c.baseLatency||0);
  function tone(hz,at,len){const o=c.createOscillator(),g=c.createGain(),t=c.currentTime+at;g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(.25,t+.008);g.gain.setValueAtTime(.25,t+len-.012);g.gain.linearRampToValueAtTime(0,t+len);
    o.frequency.value=hz;o.connect(g).connect(c.destination);o.start(t);o.stop(t+len+.01);live.push(o);o.onended=()=>{live=live.filter(x=>x!==o)}}
  const quiet=()=>{for(const o of live)try{o.stop()}catch(_){}live=[]};
  function started(){quiet();txBad=false;clearTimeout(warnT);clearTimeout(backT);if(!on())return;
    // pysähdyksissä oleva tai hidas äänilaite soisi vasta mikrofonin auettua: silloin aloitusääntä ei soiteta
    if(ready()&&c.state==="running"&&late()+.06<MIC_OPENS-.05)tone(1000,0,.06);
    warnT=setTimeout(()=>{if(!tx||!mic)return;const t=mic.getAudioTracks()[0];toast(T("Lähetysaikaa on jäljellä 20 sekuntia"));if(navigator.vibrate)navigator.vibrate([200,100,200]);if(!ready()||c.state!=="running")return;
      t.enabled=false;tone(1400,.03,.1);tone(1400,.2,.1);backT=setTimeout(()=>{if(tx&&mic&&mic.getAudioTracks()[0]===t)t.enabled=true},400+late()*1000)},WARN_MS)}
  // lopetusääni vasta, kun lähetys on jo pois; katkenneesta lähetyksestä kolme ääntä
  function ended(){clearTimeout(warnT);clearTimeout(backT);quiet();const bad=txBad;txBad=false;if(!on()||!ready())return;const play=()=>{if(tx)return;if(bad)for(const t of [.2,.42,.64])tone(880,t,.13);else tone(560,.2,.1)};
    if(c.state==="running")play();else{const t=Date.now();c.resume().then(()=>{if(Date.now()-t<1500)play()}).catch(()=>{})}}      // myöhässä heräävä äänilaite ei soita vanhaa ääntä
  {const f=showTx;showTx=()=>{f();if(tx!==was){was=tx;tx?started():ended()}}}
  setInterval(()=>{if(listening&&on())ready();else if(c&&c.state==="running"&&!live.length)c.suspend().catch(()=>{})},1000);
  const b=$("beepBtn"),draw=()=>{txt(b,T("Lähetyksen merkkiääni")+": "+T(on()?"päällä":"pois"));b.classList.toggle("on",on())};
  b.onclick=()=>{if(tx||st.tx)return;P.beep=!on();keep();draw();if(on()&&ready())tone(1000,.05,.06)};draw()}
