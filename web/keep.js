"use strict";
// Kuuntelu näkyy puhelimelle musiikkisoittimena: hiljainen ääni soi taustalla, jotta puhelin ei sulje sivua.
// Radion ääni kulkee omaa reittiään, eikä tämä koske siihen eikä mikrofoniin.
let still=null;
function keepAlive(on){const s="mediaSession" in navigator?navigator.mediaSession:null;
  if(window.LbkApp)LbkApp.listening(on);
  if(!on){if(still)still.pause();if(s)s.playbackState="paused";return}
  if(!still){still=new Audio("/silence.wav");still.loop=true;
    if(s)for(const [k,f] of [["play",()=>listen()],["pause",()=>{if(!onPhone)hangup()}],["stop",()=>{if(!onPhone)hangup()}]])try{s.setActionHandler(k,()=>mediaKey(k,f))}catch(_){}}
  if(s){if(window.MediaMetadata)s.metadata=new MediaMetadata({title:"LBKREMOTE",artist:T("Radion kuuntelu"),artwork:[{src:"/icon.svg",sizes:"any",type:"image/svg+xml"}]});s.playbackState="playing"}
  still.play().catch(()=>{})}
// puhelu tai toinen ohjelma on voinut pysäyttää soittimen: jatketaan, kun sivulle palataan
{const again=()=>{if(listening&&!onPhone&&still&&still.paused&&!document.hidden)keepAlive(true)};document.addEventListener("visibilitychange",again);document.addEventListener("pointerup",again)}
// tavallinen sulkeminen tai uudelleenlataus jättää merkin; jos merkkiä ei ole, puhelin sulki sivun itse (näkyy lokissa)
const killed=!!sessionStorage.lbkListen&&!sessionStorage.lbkBye;delete sessionStorage.lbkBye;
addEventListener("pagehide",()=>{sessionStorage.lbkBye=1});addEventListener("pageshow",e=>{if(e.persisted)delete sessionStorage.lbkBye});
