"use strict";
// Mikrofonin säädöt isoilla napeilla ja kokeilu: puhe palvelimen muistiin, kuuntelu ja ehdotus säädöiksi. Mitään ei lähetetä; PTT keskeyttää kokeilun.
var trialOpen=()=>{};
{const SAY_S=6,box=el("div"),h=el("b","",""),p=el("p"),l=el("ul"),r=el("div","tRows"),f=el("div","vFoot");box.id="trial";box.hidden=true;box.setAttribute("role","dialog");p.setAttribute("role","status");
  box.append(h,p,l,r,f);document.body.append(box);
  let state="",timer=null,left=0,name="",from=null,to=null,snd=null,first=null;
  const now=()=>({g:micGain(),b:micTone(),h:P.hush||0}),same=(a,b)=>a.g===b.g&&a.b===b.b&&a.h===b.h;
  const hushName=n=>T(["ei vaimennusta","vaimennus","vahva vaimennus"][n]);
  const btn=(t,go,main)=>{const b=el("button",main?"on":"",t);b.onclick=()=>{if(navigator.vibrate)navigator.vibrate(15);go(b)};f.append(b);return b};
  // äänet haetaan valmiiksi; nappi kertoo heti, että ääntä haetaan tai se soi. Toinen painallus lopettaa
  let got=new Map();const key=s=>[s.g,s.b,s.h].join();
  const load=s=>{const k=key(s);if(!got.has(k))got.set(k,fetch("/kokeilu.wav?"+new URLSearchParams({c:my,g:s.g,b:s.b,h:s.h})).then(r=>{if(!r.ok)throw Error(r.status);return r.blob()}).then(b=>URL.createObjectURL(b)).catch(()=>{got.delete(k);return""}));return got.get(k)};
  const forget=()=>{for(const x of got.values())x.then(u=>u&&URL.revokeObjectURL(u));got=new Map()};
  const silent=()=>{if(snd){const a=snd;snd=null;if(a.el)a.el.pause();txt(a.b,a.t);a.b.classList.remove("now");$("rx").muted=tx}};
  const micOff=()=>{if(mic&&!tx)mic.getAudioTracks()[0].enabled=false};
  function stop(){clearInterval(timer);timer=null;silent();if(state==="say"){send("trial",false,{drop:true});if(mic)mic.getAudioTracks()[0].enabled=false;$("rx").muted=tx}}
  function close(){if(box.hidden)return;stop();state="";forget();box.hidden=true}
  function draw(text,lines=[]){txt(h,T("Mikrofoni"));r.replaceChildren();txt(p,text);l.replaceChildren(...lines.map(x=>el("li","",x)));l.hidden=!lines.length;f.replaceChildren()}
  // säädöt isoina nappeina: samat arvot kuin Säädöt → Mikrofoni, mikrofonikohtaisesti. FM-puhe näkyy vain FM:llä
  function rows(){const row=(name,get,max,step,put)=>{const d=el("div","tRow"),v=el("b"),t=el("span","",name),a=el("button","","−"),b=el("button","","+"),show_=()=>{txt(v,get());a.disabled=get()<=(step===5?10:0);b.disabled=get()>=max};
      for(const [x,k] of [[a,-1],[b,1]]){x.setAttribute("aria-label",name+" "+(k<0?"−":"+"));x.onclick=()=>{if(tx||st.tx)return;if(navigator.vibrate)navigator.vibrate(15);silent();put(Math.max(step===5?10:0,Math.min(max,get()+k*step)));show_()}}
      t.append(v);d.append(a,t,b);r.append(d);show_()};
    const n=micName();if(n){row(T("Vahvistus"),micGain,30,3,v=>{P.mg={...P.mg,[n]:v};keep();showMic()});row(T("Kirkkaus"),micTone,15,3,v=>{P.mt={...P.mt,[n]:v};keep();showMic()})}
    if(st.mode==="FM")row(T("FM-puhe"),()=>+$("fmLv").value,100,5,v=>{$("fmLv").value=v;$("fmLv").oninput({target:$("fmLv")})})}
  // puhe on muistissa: säätöä voi muuttaa ja kuunnella heti uudelleen
  function settled(text){draw(text);rows();const b=btn(T("Kuuntele"),b=>hear(now(),b));btn(T("Puhu uudelleen"),say);back();return b}
  const back=()=>btn(T("Takaisin"),close);
  function fail(text){stop();state="";draw(text);btn(T("Puhu uudelleen"),say,true);back()}
  function say(){if(tx||st.tx||playing!==null||recording!==null||onPhone)return;if(!mic||!listening){fail(T("Paina ensin Kuuntele ja salli mikrofoni"));return}
    stop();forget();tapeStop();name=micName();if(!send("trial",true))return;state="say";left=SAY_S;$("rx").muted=true;mic.getAudioTracks()[0].enabled=true;
    const show=()=>draw(T("Puhu nyt. Aikaa {0} s",left));show();btn(T("Keskeytä"),close);
    timer=setInterval(()=>{if(onPhone||!listening||!mic||micName()!==name){fail(T("Kokeilu keskeytyi. Yritä uudelleen."));return}
      if(--left>0){txt(p,T("Puhu nyt. Aikaa {0} s",left));return}
      clearInterval(timer);state="wait";from=now();micOff();$("rx").muted=tx;send("trial",false,from);draw(T("Hetki, ääni tulee kohta kuuluviin…"));back();timer=setInterval(()=>{if(state==="wait")fail(T("Kokeilu keskeytyi. Yritä uudelleen."))},8000)},1000)}
  async function hear(s,b){if(tx)return;const mine=snd&&snd.b===b;silent();if(mine)return;
    const a=snd={b,t:b.textContent,el:null};b.classList.add("now");txt(b,T("Haetaan ääntä…"));$("rx").muted=true;const u=await load(s);if(snd!==a)return;
    if(!u){silent();toast(T("Ääntä ei saatu. Yritä uudelleen."));return}
    a.el=new Audio(u);a.el.volume=$("rx").volume;const end=()=>{if(snd===a)silent()};a.el.onended=a.el.onerror=end;a.el.play().then(()=>{if(snd===a)txt(b,T("Soi nyt. Lopeta"))},end)}
  function result(over){const diff=!same(from,to),L=[];
    if(from.g!==to.g)L.push(T("Vahvistus {0} → {1}",from.g,to.g));if(from.b!==to.b)L.push(T("Kirkkaus {0} → {1}",from.b,to.b));if(from.h!==to.h)L.push(T("Taustamelu: {0} → {1}",hushName(from.h),hushName(to.h)));
    const say_=(over?T("Mikrofoni särkyy. Puhu vähän kauempaa.")+" ":"")+T(diff?"Kuuntele molemmat ja valitse parempi.":over?"Muut säädöt ovat kunnossa.":"Säädöt ovat kunnossa.");
    if(!diff){first=settled(say_);return}draw(say_,L);first=btn(T("Kuuntele nykyinen"),b=>hear(from,b));btn(T("Kuuntele ehdotus"),b=>hear(to,b));btn(T("Ota ehdotus käyttöön"),take,true);
    btn(T("Puhu uudelleen"),say);back()}
  function take(){if(micName()!==name){fail(T("Kokeilu keskeytyi. Yritä uudelleen."));return}
    P.mg={...P.mg,[name]:to.g};P.mt={...P.mt,[name]:to.b};P.hush=to.h;keep();showMic();send("hush",P.hush);show();from=to;silent();
    settled(T("Ehdotus on käytössä."))}
  onExtra.trial=m=>{if(state!=="wait")return;clearInterval(timer);state="done";
    if(m.why){fail(T("Puhetta ei kuulunut. Puhu lähempää tai tarkista, mikä mikrofoni on käytössä."));return}to=m.new;result(m.over);hear(from,first);load(from).then(()=>{if(state==="done"&&!same(from,to))load(to)})};
  trialOpen=()=>{if(tx||st.tx||playing!==null||onPhone)return;state="";draw(T("Puhu 6 sekuntia niin kuin yhteydessä. Sitten kuulet, miltä kuulostat. Mitään ei lähetetä."),mic?[T("Käytössä: {0}",micName())]:[T("Paina ensin Kuuntele ja salli mikrofoni")]);rows();btn(T("Kokeile mikrofonia"),say,true);back();box.hidden=false};
  {const f0=showTx;showTx=()=>{f0();if(tx)close()}}      // PTT mikrofonista: lähetys menee edelle
  addEventListener("keydown",e=>{if(e.key==="Escape")close()});
  $("trialBtn").onclick=()=>trialOpen()}
