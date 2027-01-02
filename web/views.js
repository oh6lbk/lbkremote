"use strict";
// Näkymän valinta: sama nappi joka näkymässä. Vihreä ja sininen, IC-7300-tyylinen ja karvalakkimalli.
{const root=document.documentElement,box=el("div"),list=el("div");box.id="views";box.hidden=true;box.setAttribute("role","dialog");box.setAttribute("aria-label",T("Valitse näkymä"));
  const now_=()=>P.easy?"easy":P.rig!==false||P.rigp!==false?"icom":P.blue?"blue":"green";
  const KINDS=[["green",T("Vihreä")],["blue",T("Sininen")],["icom",T("IC-7300")],["easy",T("Karvalakkimalli: isot napit")]];
  const close=()=>{box.hidden=true},open=()=>{if(tx||st.tx||playing!==null)return;for(const b of list.children)b.classList.toggle("on",b._k===now_());give.hidden=!own;spl.hidden=!P.easy;drawGo();box.hidden=false};
  function pick(k){close();if(tx||st.tx)return;
    if(k==="easy"){if(!P.easy)easySet(true);return}
    P.rig=P.rigp=k==="icom";if(k!=="icom")P.blue=k==="blue";keep();
    if(P.easy)easySet(false);else dispatchEvent(new Event("resize"));      // rig.js vaihtaa näkymän koon muuttumisesta
    if(!root.classList.contains("rig"))look();show();paint()}
  for(const [k,t] of KINDS){const b=el("button","v-"+k);b._k=k;b.append(el("i"),el("span","",t));b.onclick=()=>pick(k);list.append(b)}
  const back=el("button","vBack",T("Takaisin"));back.onclick=close;
  // radion vapautus ja uloskirjautuminen ovat täällä, jotta ne löytyvät joka näkymästä
  const give=el("button","",T("Vapauta radio")),out=el("button","",T("Kirjaudu ulos")),foot=el("div","vFoot");
  give.onclick=()=>{close();$("ownBtn").click()};
  out.onclick=()=>{if(tx||st.tx||!confirm(T("Kirjaudutaanko ulos? Seuraavalla kerralla kysytään PIN-koodi.")))return;close();if(own)send("give");$("logout").click()};
  // virta: molemmat napit aina näkyvissä, sillä ohjelma ei aina tiedä, onko radio päällä. Vapaana oleva radio otetaan ensin käyttöön
  const on=el("button","vPwr vOn",T("Radio päälle")),off=el("button","vPwr",T("Radio pois"));
  on.onclick=()=>{if(tx||st.tx)return;close();if(own){$("pwrOn").click();toast(T("Radio käynnistyy"));return}
    $("takeBtn").click();let n=0;const t=setInterval(()=>{if(++n>24||own&&st.link)clearInterval(t);else if(own&&n>5){clearInterval(t);if(!tx){$("pwrOn").click();toast(T("Radio käynnistyy"))}}},500)};
  off.onclick=()=>{if(tx||st.tx)return;close();if(own)$("pwrOff").click();else toast(T("Ota ensin radio käyttöön"))};
  // sovellus muistaa radioiden osoitteet: toiseen pääsee yhdellä napilla. Tämä radio vapautetaan ensin
  const goes=el("span");goes.style.display="contents";
  function drawGo(){goes.replaceChildren();if(!window.LbkApp||!LbkApp.places)return;let l=[];try{l=JSON.parse(LbkApp.places()||"[]")}catch(_){}
    const rest=l.filter(x=>x.u!==location.origin),name=x=>T(x.n)+(l.filter(y=>y.n===x.n).length>1?" "+x.u.slice(8).split(/[.:]/)[0]:"");
    for(const x of rest){const b=el("button","vGo",T("Siirry: {0}",name(x)));b.onclick=()=>{if(tx||st.tx)return;close();if(own)send("give");hangup();setTimeout(()=>LbkApp.goPlace(x.u),300)};goes.append(b)}
    if(!rest.length){const b=el("button","vGo",T("Lisää toinen radio"));b.onclick=()=>{if(tx||st.tx)return;close();if(own)send("give");hangup();setTimeout(()=>LbkApp.addPlace(),300)};goes.append(b)}}
  const spl=el("button","vGo",T("Split"));spl.onclick=()=>{if(tx||st.tx)return;close();easySplit()};      // muissa näkymissä SPLIT on jo esillä
  const tri=el("button","vGo",T("Kokeile mikrofonia"));tri.onclick=()=>{if(tx||st.tx)return;close();trialOpen()};
  foot.append(on,off,tri,spl,goes,give,out,back);box.append(el("b","",T("Valitse näkymä")),list,foot);document.body.append(box);
  box.onclick=e=>{if(e.target===box)close()};addEventListener("keydown",e=>{if(e.key==="Escape")close()});
  {const f=showTx;showTx=()=>{f();if(tx)close()}}      // lähetys mikrofonin painikkeesta: valikko pois tieltä
  for(const b of document.querySelectorAll(".viewBtn"))b.onclick=open}
