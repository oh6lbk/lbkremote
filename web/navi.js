"use strict";
// Navi: LBKREMOTE-sovellus avaa Google Mapsin, ja radio jää kuulumaan. Lähettää voi kelluvasta PTT-napista tai Bluetooth-mikrofonista,
// aina vain nappi pohjassa. Sivu ei ole silloin näkyvissä, joten ilmoitukset näytetään puhelimen omina ilmoituksina.
globalThis.naviOn=false;globalThis.naviGo=null;globalThis.naviSplit=false;   // naviSplit: kartta ja radio jaetulla näytöllä
if(window.LbkApp&&LbkApp.navi){let mine=false,last="";
  const now2=()=>onPhone?["off","Puhelu"]:!ws||ws.readyState!==1?["off","Ei yhteyttä"]:!own?["off","Radio vapaana"]:!st.link?["off","Ei vastaa"]:tx?["tx","LÄHETÄT"]:st.tx||playing!==null?["off","Lähetys"]:isCw()?["off","CW"]:!mic?["off","Ei mikrofonia"]:["rx","PTT"];
  const tellApp=()=>{if(!naviOn)return;const [k,s]=now2(),id=k+s+!!P.en;if(id!==last){last=id;LbkApp.floating(k,T(s))}};
  naviGo=()=>{if(tx||st.tx||playing!==null||onPhone)return;if(LbkApp.naviAs)ask.hidden=false;else LbkApp.navi()};
  const ask=el("div","vAsk"),go=(s,half)=>{const b=el("button","",T(s));b.onclick=()=>{ask.hidden=true;if(!tx&&!st.tx&&!onPhone)LbkApp.naviAs(half)};return b},no=el("button","",T("Takaisin"));
  ask.hidden=true;ask.setAttribute("role","dialog");no.onclick=()=>{ask.hidden=true};ask.append(go("Iso kartta",false),go("Kartta ja radio",true),no);document.body.append(ask);
  naviSplit=!!LbkApp.split&&LbkApp.split()===true;window.appSplit=on=>{naviSplit=on};globalThis.naviFull=()=>{if(!tx&&LbkApp.full)LbkApp.full()};if(LbkApp.mapFull)globalThis.naviMap=()=>{if(!tx&&!st.tx)LbkApp.mapFull()};
  window.appNavi=on=>{naviOn=on;last="";if(!on&&mine){mine=false;unkey()}tellApp()};
  window.appFloat=on=>{if(on){if(!naviOn||tx&&!tailT)return;key();mine=tx}else if(mine){mine=false;release()}tellApp()};
  window.appTick=()=>{if(naviOn&&tx)send("hold")};
  {const f=showTx;showTx=()=>{f();if(tx)ask.hidden=true;tellApp()}}{const f=show;show=()=>{f();tellApp()}}{const f=toast;toast=s=>{f(s);if(naviOn)LbkApp.say(String(s))}}
  setInterval(tellApp,500)}
