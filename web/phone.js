"use strict";
// Puhelu (LBKREMOTE-sovellus kertoo siitä): radio hiljenee, mikrofoni sulkeutuu ja lähetys on lukossa puhelun ajan.
// Kuuntelu palaa puhelun jälkeen itse, lähetys ei koskaan. Lukko on app.js:n send-funktiossa, joten se koskee kaikkia lähetystapoja.
{let need=false,tries=0,t,why0="",passed=false,told=false;
  const second=w=>/^toinen mikrofoni/.test(w);      // pelkkä toinen avoin mikrofoni on vain epäily, ei varma puhelu
  const shut=()=>{drop();if(mic)mic.getTracks().forEach(x=>x.stop());mic=null;$("rx").srcObject=null};
  const showPhone=()=>{$("phoneBar").hidden=!onPhone;txt($("phoneTxt"),T(listening?"Puhelu: radio on hiljaa ja lähetys lukossa. Kuuntelu jatkuu puhelun jälkeen itsestään.":"Puhelu: lähetys on lukossa puhelun ajan."))};
  window.appCall=(on,why)=>{if(on===onPhone)return;
    // langallisen mikrofonin kanssa puhelin näyttää kaksi mikrofonia ilman puheluakin, ja käyttäjän ohittamaa epäilyä ei toisteta
    if(on&&second(why)&&(passed||wirePlugged())&&window.LbkApp&&LbkApp.callOver){if(!told){told=true;send("cwlog","puheluepäily ohitettu: "+why)}LbkApp.callOver();return}
    if(on)why0=why;else if(why==="painettiin"&&second(why0))passed=true;clearTimeout(t);
    if(on){msgStop();recStop(false);tapeStop();cwEnd();typeEnd();unkey();send("ptt",false);onPhone=true;need=false;shut();if(still)still.pause();send("cwlog","puhelu alkoi: "+why);showPhone();show();return}
    onPhone=false;showPhone();send("cwlog","puhelu loppui: "+why);show();
    if(listening){need=true;tries=0;back()}};
  // mikrofoni ei aina aukea heti puhelun jälkeen eikä sivun ollessa taustalla: kuunnellaan ensin ilman sitä ja yritetään uudelleen
  async function back(){if(!need||!listening||onPhone)return;if(still)still.play().catch(()=>{});
    if(!pc&&ws&&ws.readyState===1)call().catch(()=>{});
    if(tries===0){tries=1;t=setTimeout(back,1200);return}
    if(document.hidden&&!window.naviOn||tries>5)return;tries++;await swapMic();
    if(mic)need=false;else if(need){clearTimeout(t);t=setTimeout(back,3000)}}
  document.addEventListener("visibilitychange",()=>{if(!document.hidden&&need){tries=1;clearTimeout(t);t=setTimeout(back,500)}});
  $("phoneGo").onclick=()=>{if(window.LbkApp&&LbkApp.callOver)LbkApp.callOver();else appCall(false,"sivu")};
  showPhone();if(window.LbkApp&&LbkApp.callState)LbkApp.callState()}
