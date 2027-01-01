"use strict";
// LBKREMOTE-sovellus (Android) näyttää tämän saman sivun ja antaa sille puhelimen äänenvoimakkuuspainikkeet.
// Selaimessa LbkApp puuttuu, eikä mikään tässä tiedostossa ole käytössä.
if(window.LbkApp){
  const VOL=[["off","Äänenvoimakkuuspainike: ääni"],["both","Äänenvoimakkuuspainikkeet: PTT"],["up","Äänenvoimakkuus ylös: PTT"],["down","Äänenvoimakkuus alas: PTT"]];
  let mine=false;$("appSet").hidden=false;
  const name=()=>txt($("volPtt"),T(VOL.find(v=>v[0]===LbkApp.volume())[1]));name();
  $("volPtt").onclick=()=>{if(tx)return;const n=VOL[(VOL.findIndex(v=>v[0]===LbkApp.volume())+1)%VOL.length][0];LbkApp.setVolume(n);name();if(n==="both")toast(T("Äänenvoimakkuuspainike lähettää nyt, kun pidät sitä pohjassa"))};
  $("appAddr").onclick=()=>{if(!tx)LbkApp.address()};
  window.appPtt=on=>{if(on){if(document.hidden||tx&&!tailT)return;key();mine=tx}else if(mine){mine=false;release()}};
  window.appStop=()=>{if(listening)hangup()};
}
