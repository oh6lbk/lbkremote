"use strict";
// Näkymä, joka muistuttaa IC-7300:n etupaneelia. Kolme kokoa: l = tietokone ja tabletti, s = puhelin vaakatasossa, p = puhelin pystyssä.
// Sivun omat napit siirretään paneeliin ja takaisin, joten PTT, suojat ja säädöt ovat samat kuin muissa näkymissä.
{const root=document.documentElement,homes=new Map(),E=(t,id,s)=>{const e=document.createElement(t);if(id)e.id=id;if(s)e.textContent=s;return e};
  const rig=E("div","rig"),L=E("div","rigL"),M=E("div","rigM"),R=E("div","rigR"),lcd=E("div","rigLcd"),top=E("div","rigTop"),cwBox=E("div","rigCw"),rowA=E("div","rigA"),rowB=E("div","rigB"),keysR=E("div","rigKeys"),scanR=E("div","rigScan");
  const info=E("div","rigInfo"),pBand=E("section","p-band"),pMode=E("section","p-mode");pBand.className=pMode.className="panel";
  const box=E("div","rigP"),ctl=E("div","rigCtl"),row=E("div","rigRow"),bandBox=E("div","rigBands");let on="";
  const btn=(s,act)=>{const b=E("button","",s);b.onclick=act;return b};
  const tags=E("div","rigTags"),clock=E("time"),name=E("div","rigName","LBKREMOTE");name.append(E("small","",T("Etäohjaus")+" IC-7300"));
  const power=btn("",()=>$(st.link?"pwrOff":"pwrOn").click()),ab=btn("A/B",()=>{if(own&&st.link&&!tx)$("swap").click()}),tuner=btn("TUNER",()=>{if(own&&st.link&&!tx)$("tunerBtn").click()});
  const STEPS=[10,100,1000,5000,12500],step=btn("",()=>{P.step=STEPS[(STEPS.indexOf(P.step)+1)%STEPS.length];keep();show()});step.id="rigStep";

  // pyöritettävä säädin: käyttää sivun omaa liukusäädintä. Vedetään ylös tai oikealle, tai hiiren rullalla
  const turners=[];
  function rotary(label,input,swap){const d=E("div"),k=E("i"),t=E("button"),v=E("b");d.className="rot";d.append(k,t,v);k.tabIndex=0;k.setAttribute("role","slider");let id=null,x0,y0,v0;
    const set=n=>{const r=input(),s=+r.step||1,w=Math.max(+r.min,Math.min(+r.max,Math.round(n/s)*s));if(w!==+r.value){r.value=w;r.dispatchEvent(new Event("input",{bubbles:true}))}draw()};
    const draw=()=>{const r=input(),u=(r.value-r.min)/(r.max-r.min);k.style.setProperty("--r",-140+280*u+"deg");txt(t,label());txt(v,r.value);for(const [a,x] of [["aria-label",label()],["aria-valuemin",r.min],["aria-valuemax",r.max],["aria-valuenow",r.value]])if(k.getAttribute(a)!==x)k.setAttribute(a,x)};
    k.onpointerdown=e=>{e.preventDefault();k.focus({preventScroll:true});id=e.pointerId;try{k.setPointerCapture(id)}catch(_){}x0=e.clientX;y0=e.clientY;v0=+input().value};
    k.onpointermove=e=>{if(e.pointerId===id)set(v0+(e.clientX-x0+y0-e.clientY)/160*(input().max-input().min))};k.onpointerup=k.onpointercancel=()=>id=null;
    k.addEventListener("wheel",e=>{e.preventDefault();set(+input().value-Math.sign(e.deltaY)*(input().max-input().min)/40)},{passive:false});
    k.onkeydown=e=>{const n={ArrowUp:1,ArrowRight:1,ArrowDown:-1,ArrowLeft:-1}[e.key];if(n){e.preventDefault();set(+input().value+n*(input().max-input().min)/40)}};
    if(swap)t.onclick=()=>{swap();draw()};else t.tabIndex=-1;turners.push(draw);return d}
  const level=k=>levels.find(d=>d._k===k).querySelector("input");
  const rotV=rotary(()=>T("RX-ääni"),()=>$("vol")),rotR=rotary(()=>(P.rsql?"SQL":"RF GAIN")+" ⇄",()=>level(P.rsql?"sql":"rf"),()=>{P.rsql=!P.rsql;keep()});

  const scanB=E("button","",T("Selaa"));scanB.onclick=()=>{const o=box.classList.toggle("scan");scanB.classList.toggle("on",o);box.scrollTop=0};
  scanR.addEventListener("click",()=>{box.classList.remove("scan");scanB.classList.remove("on")});
  const softBand=E("button","",T("Bandi")),softMode=E("button","",T("Lähete"));softBand.dataset.t="band";softMode.dataset.t="mode";
  // CW-nappi: ensin CW:lle, sen jälkeen iso lukuikkuna auki ja kiinni
  const softCw=btn("CW",e=>{e.stopPropagation();if(!own||!st.link||tx||st.tx)return;if(P.tab!=="tune")tab("tune");if(!isCw())send("mode","CW",{data:false});else if(typing||P.big)typeLeave();else $("rdBig").click()});softCw.className="cwk";

  const move=(to,...l)=>{for(const e of l){if(!homes.has(e)&&e.parentNode){const c=document.createComment("");e.before(c);homes.set(e,c)}to.append(e)}};
  function enter(m){const s=m==="s";on=m;root.classList.remove("blue","light");root.classList.add("rig","rig"+m);$("wideCss").disabled=true;
    if(m==="p"){upright();return}
    rig.replaceChildren(L,M,R);M.append(lcd,...(s?[]:[rowA,rowB]));R.append(keysR,scanR);lcd.append(top,cwBox);      // paneeli on sivulla ennen siirtoja, jotta $ löytää siirretytkin osat
    const nav=$("tabs");move(top,tags,$("net"),...(s?[$("keyIn")]:[]),$("ownBtn"),$("viewBtn"),clock);
    move(lcd,top,document.querySelector(".dial"),$("scanBar"),document.querySelector(".scope"),pBand,pMode,...["set","mem","dx","log","met"].map(x=>$("p-"+x)),cwBox,nav);
    move($("freq").parentNode,info);move(cwBox,$("cwRead"),$("cwbar"),$("tyTune"),$("cwType"));nav.append(softBand,softMode,softCw);txt(nav.querySelector("[data-t=tune]"),T("Spektri"));
    const scan=[$("scanBand"),$("scanMem")];
    if(s){move(pBand,$("bands"),$("steps"),scanR);move(pMode,$("modes"),$("quick"));move(L,$("hear"),$("tone"),$("ptt"),$("keys"),$("kNum"));keysR.append(ab);move(keysR,$("splitBtn"));move(R,$("vfo"));R.append(step);move(R,$("ritBtn"))}
    else{L.append(name);move(L,$("hear"));L.append(power,rotV,rotR);move(L,$("kNum"),$("ptt"),$("keys"));move(rowA,$("bands"));move(rowB,$("modes"),$("quick"));
      keysR.append(ab);move(keysR,$("splitBtn"),$("ritBtn"),$("keyIn"));keysR.append(tuner);move(keysR,$("tone"));move(R,$("vfo"),$("steps"));R.append(scanR)}
    move(scanR,...scan);$("quick").hidden=false;ready2(s)}
  function ready2(s){rig.hidden=false;view.bg="#03070b";rigDial=dial;
    if(P.tab==="tune"||s&&P.tab==="met"||!$("p-"+P.tab))tab("tune");else tab(P.tab);document.querySelector("meta[name=theme-color]").content="#131416"}
  // pystyssä alarivi on sivun oma, joten CW-näppäimet ja kirjoitus toimivat kuten tavallisessa näkymässä
  function upright(){rig.replaceChildren(lcd,box);lcd.append(top);box.append(ctl,row,bandBox,scanR);move(top,tags,$("net"),$("ownBtn"),$("viewBtn"));move(lcd,document.querySelector(".dial"),$("scanBar"),document.querySelector(".scope"),$("tabs"));
    ctl.append(rotV,rotR);move(ctl,$("vfo"));move(row,$("ritBtn"),$("splitBtn"));row.append(ab);move(row,$("keyIn"));move(box,$("steps"),$("modes"));move(box,$("quick"));$("quick").hidden=false;box.append(scanR);move(bandBox,$("bands"));bandBox.append(scanB);move(scanR,$("scanBand"),$("scanMem"));box.append(bandBox);
    move(rig,...["set","mem","dx","log","met"].map(x=>$("p-"+x)),document.querySelector("footer"));ready2(false)}
  function leave(){on="";rigDial=null;for(const [e,c] of [...homes].reverse())c.replaceWith(e);homes.clear();for(const b of [softBand,softMode,softCw,pBand,pMode,info,tags,clock])b.remove();for(const b of [L,M,R,lcd,top,cwBox,rowA,rowB,keysR,scanR,box,ctl,row,bandBox])b.replaceChildren();
    txt($("tabs").querySelector("[data-t=tune]"),T("Viritys"));rig.hidden=true;root.classList.remove("rig","rigl","rigs","rigp","rigcw");$("wideCss").disabled=false;look();tab($("p-"+P.tab)?P.tab:"tune")}
  // nappien siirto katkaisisi painalluksen seurannan, joten lähetys lopetetaan ensin. Kesken kirjoittamisen ei vaihdeta
  function fit(){const wide=innerWidth>innerHeight,want=P.easy?"":wide?(P.rig===false||innerWidth<640?"":innerHeight<=520?"s":"l"):P.rigp===false||innerHeight<560?"":"p";if(want===on)return;
    const a=document.activeElement;if(a&&a.matches&&a.matches("input:not([type=range]),select")&&a.getClientRects().length)return;     // kirjoitus kesken; piilotettu kenttä ei estä
    if(tx)unkey();cwEnd();if(on)leave();if(want)enter(want);show();paint()}

  // viritysnuppi: pykälöity reuna ja sormikuoppa
  function dial(g,R,rot){const w=Math.max(6,R*.1),grad=(x,y,r,l)=>{const q=g.createRadialGradient(x,y,0,x,y,r);l.forEach(([p,c])=>q.addColorStop(p,c));return q};
    g.fillStyle="#131517";g.beginPath();g.arc(0,0,R-1,0,7);g.fill();g.strokeStyle="#53585d";g.lineWidth=Math.max(1.5,R*.022);g.beginPath();for(let i=0;i<72;i++){const a=rot+i*Math.PI/36,c=Math.cos(a),s=Math.sin(a);g.moveTo(c*(R-w),s*(R-w));g.lineTo(c*(R-2),s*(R-2))}g.stroke();
    g.fillStyle=grad(-R*.15,-R*.38,R*1.25,[[0,"#50555a"],[.45,"#27292c"],[1,"#141618"]]);g.beginPath();g.arc(0,0,R-w,0,7);g.fill();g.strokeStyle="#5f6469";g.lineWidth=1;g.stroke();
    const x=Math.cos(rot)*R*.56,y=Math.sin(rot)*R*.56,r=R*.21;g.fillStyle=grad(x,y+r*.5,r*1.3,[[0,"#45494e"],[1,"#08090a"]]);g.beginPath();g.arc(x,y,r,0,7);g.fill();g.strokeStyle="#6b7075";g.stroke()}

  function draw(){if(!on)return;const l=[[st.mode?st.mode+(st.data?"-D":""):"–",1],[width()?"FIL"+(st.filter||"–")+(isCw()?" "+width():""):"",1],[st.agc?"AGC-"+["","F","M","S"][st.agc]:"",0],[st.att?"ATT":st.amp?"P.AMP"+st.amp:"",0],[st.nb?"NB":"",0],[st.nr?"NR":"",0],[st.notch?"NOTCH":"",0],[st.comp?"COMP":"",0]].filter(x=>x[0]),key=l.join();
    if(tags._k!==key){tags._k=key;tags.textContent="";for(const [s,m] of l){const e=E("span","",s);if(m)e.className="m";tags.append(e)}}
    txt(clock,new Date().toISOString().slice(11,16)+" UTC");root.classList.toggle("rigcw",isCw());softCw.classList.toggle("on",isCw());tuner.classList.toggle("on",st.tuner>0);ab.disabled=power.disabled=!own;txt(power,T(st.link?"Radio pois":"Radio päälle"));
    const q=P.step<1000?P.step+" Hz":(P.step/1000).toLocaleString(P.en?"en":"fi")+" kHz";txt(step,q);box.classList.toggle("on",P.tab==="tune");
    txt(info,st.tx?"PO "+watts(st.po||0)+" W   SWR "+swr(st.swr||0).toFixed(1)+"   ALC "+Math.round((st.alc||0)/1.2)+" %":T("Askel {0}",q));for(const t of turners)t()}
  {const f=show;show=()=>{f();draw();txt($("rigpBtn"),T(P.rigp===false?"Pystynäkymä: tavallinen":"Pystynäkymä: IC-7300"));txt($("rigBtn"),T(P.rig===false?"Leveä näkymä: tavallinen":"Leveä näkymä: IC-7300"))}}
  {const f=tab;tab=t=>{f(t);box.classList.toggle("on",t==="tune")}}
  // avoin sivu suljetaan samasta napista; bandin tai lähetelajin valinta palaa pienellä näytöllä spektriin
  $("tabs").addEventListener("click",e=>{const b=e.target.closest("button");if(on&&b&&b.dataset.t&&b.dataset.t===P.tab&&P.tab!=="tune"){e.stopImmediatePropagation();tab("tune")}},true);
  for(const p of [pBand,pMode])p.addEventListener("click",e=>{if(e.target.closest("#bands button,#modes button,#rigScan button"))tab("tune")});
  $("rigBtn").onclick=()=>{if(tx)return;P.rig=P.rig===false;keep();if(P.rig&&innerWidth<=innerHeight)toast(T("Tämä näkymä tulee käyttöön, kun näyttö on vaakatasossa"));fit();show()};
  $("rigpBtn").onclick=()=>{if(tx)return;P.rigp=P.rigp===false;keep();if(P.rigp&&innerWidth>innerHeight)toast(T("Tämä näkymä tulee käyttöön, kun näyttö on pystyssä"));fit();show()};
  rig.hidden=true;$("app").prepend(rig);addEventListener("resize",fit);document.addEventListener("focusout",()=>setTimeout(fit,300));setInterval(()=>{draw();fit()},500);fit();show()}
