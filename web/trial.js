"use strict";
// Mikrofonin kokeilu: puhe palvelimen muistiin, kuuntelu ja ehdotus säädöiksi. Mitään ei lähetetä; PTT keskeyttää kokeilun.
var trialOpen=()=>{};
{const SAY_S=6,box=el("div"),h=el("b","",""),p=el("p"),l=el("ul"),f=el("div","vFoot");box.id="trial";box.hidden=true;box.setAttribute("role","dialog");p.setAttribute("role","status");
  box.append(h,p,l,f);document.body.append(box);
  let state="",timer=null,left=0,name="",from=null,to=null,snd=null;
  const now=()=>({g:micGain(),b:micTone(),h:P.hush||0}),same=(a,b)=>a.g===b.g&&a.b===b.b&&a.h===b.h;
  const hushName=n=>T(["ei vaimennusta","vaimennus","vahva vaimennus"][n]);
  const btn=(t,go,main)=>{const b=el("button",main?"on":"",t);b.onclick=go;f.append(b);return b};
  const silent=()=>{if(snd){const a=snd;snd=null;a.pause();$("rx").muted=tx}};
  const micOff=()=>{if(mic&&!tx)mic.getAudioTracks()[0].enabled=false};
  function stop(){clearInterval(timer);timer=null;silent();if(state==="say"){send("trial",false,{drop:true});if(mic)mic.getAudioTracks()[0].enabled=false;$("rx").muted=tx}}
  function close(){if(box.hidden)return;stop();state="";box.hidden=true}
  function draw(text,lines=[]){txt(h,T("Mikrofonin kokeilu"));txt(p,text);l.replaceChildren(...lines.map(x=>el("li","",x)));l.hidden=!lines.length;f.replaceChildren()}
  const back=()=>btn(T("Takaisin"),close);
  function fail(text){stop();state="";draw(text);btn(T("Puhu uudelleen"),say,true);back()}
  function say(){if(tx||st.tx||playing!==null||recording!==null||onPhone)return;if(!mic||!listening){fail(T("Paina ensin Kuuntele ja salli mikrofoni"));return}
    stop();tapeStop();name=micName();if(!send("trial",true))return;state="say";left=SAY_S;$("rx").muted=true;mic.getAudioTracks()[0].enabled=true;
    const show=()=>draw(T("Puhu nyt. Aikaa {0} s",left));show();btn(T("Keskeytä"),close);
    timer=setInterval(()=>{if(onPhone||!listening||!mic||micName()!==name){fail(T("Kokeilu keskeytyi. Yritä uudelleen."));return}
      if(--left>0){txt(p,T("Puhu nyt. Aikaa {0} s",left));return}
      clearInterval(timer);state="wait";from=now();micOff();$("rx").muted=tx;send("trial",false,from);draw(T("Hetki…"));back();timer=setInterval(()=>{if(state==="wait")fail(T("Kokeilu keskeytyi. Yritä uudelleen."))},8000)},1000)}
  function hear(s){if(tx)return;silent();const a=new Audio("/kokeilu.wav?"+new URLSearchParams({c:my,g:s.g,b:s.b,h:s.h,t:Date.now()}));a.volume=$("rx").volume;snd=a;$("rx").muted=true;a.onended=a.onerror=()=>{if(snd===a)silent()};a.play().catch(()=>{if(snd===a)silent()})}
  function result(over){const diff=!same(from,to),L=[];
    if(from.g!==to.g)L.push(T("Vahvistus {0} → {1}",from.g,to.g));if(from.b!==to.b)L.push(T("Kirkkaus {0} → {1}",from.b,to.b));if(from.h!==to.h)L.push(T("Taustamelu: {0} → {1}",hushName(from.h),hushName(to.h)));
    draw((over?T("Mikrofoni särkyy. Puhu vähän kauempaa.")+" ":"")+T(diff?"Kuuntele molemmat ja valitse parempi.":over?"Muut säädöt ovat kunnossa.":"Säädöt ovat kunnossa."),L);
    if(diff){btn(T("Kuuntele nykyinen"),()=>hear(from));btn(T("Kuuntele ehdotus"),()=>hear(to));btn(T("Ota ehdotus käyttöön"),take,true)}else btn(T("Kuuntele"),()=>hear(from));
    btn(T("Puhu uudelleen"),say);back()}
  function take(){if(micName()!==name){fail(T("Kokeilu keskeytyi. Yritä uudelleen."));return}
    P.mg={...P.mg,[name]:to.g};P.mt={...P.mt,[name]:to.b};P.hush=to.h;keep();showMic();send("hush",P.hush);show();from=to;silent();
    draw(T("Ehdotus on käytössä."));btn(T("Kuuntele"),()=>hear(from));btn(T("Puhu uudelleen"),say);back()}
  onExtra.trial=m=>{if(state!=="wait")return;clearInterval(timer);state="done";
    if(m.why){fail(T("Puhetta ei kuulunut. Puhu lähempää tai tarkista, mikä mikrofoni on käytössä."));return}to=m.new;result(m.over);hear(from)};
  trialOpen=()=>{if(tx||st.tx||playing!==null||onPhone)return;state="";draw(T("Puhu 6 sekuntia niin kuin yhteydessä. Sitten kuulet, miltä kuulostat. Mitään ei lähetetä."),mic?[T("Käytössä: {0}",micName())]:[]);btn(T("Aloita"),say,true);back();box.hidden=false};
  {const f0=showTx;showTx=()=>{f0();if(tx)close()}}      // PTT mikrofonista: lähetys menee edelle
  addEventListener("keydown",e=>{if(e.key==="Escape")close()});
  $("trialBtn").onclick=()=>trialOpen()}
