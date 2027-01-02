"use strict";
// Bluetooth-mikrofonin PTT-painike (esim. Inrico B01). Ääni kulkee puhelimen tavallista reittiä; painike lähettää
// omalla yhteydellään tekstin +PTT=P tai +PTTS=P (painettu) ja +PTT=R tai +PTTS=R (vapautettu), BLE-painike joko saman tekstin tai tavun 1/0.
class PttText{
  constructor(){this.s=""}
  feed(b){const out=[];if(b.length===1&&b[0]<2){this.s="";return[b[0]===1]}
    for(const x of b){this.s=(this.s+String.fromCharCode(x)).slice(-16);const m=this.s.match(/\+PTTS?=([PR])$/);if(!m)continue;out.push(m[1]==="P");this.s=""}
    return out}}
// sama painallus voi toistua: uusi lähetys alkaa vain uudesta painalluksesta, ei katkaistun lähetyksen toistosta
class PttHold{
  constructor(){this.on=false;this.at=-1e9}
  step(down,now){const again=this.on&&now-this.at<1500;this.at=now;if(!down){this.on=false;return"up"}this.on=true;return again?"":"down"}}
if(typeof module!=="undefined")module.exports={PttText,PttHold};
else{
  const SPP="00001101-0000-1000-8000-00805f9b34fb",btn={spp:$("btSpp"),ble:$("btBle")};let kind=null,stop=null,mine=false,unknown=0,retryT,turn=0,linked=false,brokeAt=-1e9;
  // palvelin kirjaa vasta, kun radio on otettu käyttöön: sitä ennen tulleet odottavat kellonaikoineen
  const notes=[],flush=()=>{while(own&&notes.length&&send("cwlog",notes[0]))notes.shift()};setInterval(flush,1000);
  const note=s=>{if(notes.length<60)notes.push("painike "+new Date().toTimeString().slice(0,8)+": "+s);flush()};
  const text=(s)=>{txt($("btTxt"),s?T(s):"");for(const k in btn)btn[k].classList.toggle("on",kind===k)};
  const up=()=>{if(mine){mine=false;release()}};
  // painikkeen tuntemattomatkin viestit lokiin, jotta uudelle mikrofonille voi lisätä tuen
  // jaetulla näytöllä kartan koskettaminen ei katkaise lähetystä, jota Bluetooth-mikrofonin nappi pitää päällä
  globalThis.btTx=()=>!!window.LbkApp&&mine&&tx&&linked;
  globalThis.btState=()=>!kind?0:linked?2:1;      // 0 = ei käytössä, 1 = yhdistetään, 2 = yhdistetty
  let heap=[],heapT;const raw=b=>{if(unknown>=30)return;heap.push(...b);clearTimeout(heapT);heapT=setTimeout(()=>{unknown++;note("viesti "+heap.slice(0,60).map(x=>x.toString(16).padStart(2,"0")).join(" "));heap=[]},150)};
  addEventListener("keydown",e=>{if(kind&&e.key.length>1&&unknown++<30)note("nappain "+e.key+" "+e.code)});
  // mikrofonin sammuminen lähettää puhelimelle myös taukokäskyn: se ei saa lopettaa kuuntelua
  globalThis.mediaKey=(k,f)=>{if(k!=="play"&&window.wireOn&&wireOn())return;   // langallisen mikrofonin nappi ei lopeta kuuntelua
    if(!kind||k==="play"){f();return}note("soitin "+k);if(performance.now()-brokeAt<4000)return;const was=linked;setTimeout(()=>{if(!was||linked)f()},2500)};
  const reader=()=>{const p=new PttText(),h=new PttHold();return b=>{const all=p.feed(b);
    raw(b);
    for(const d of all){const a=h.step(d,performance.now());if(a==="up"){up();text("Mikrofonin painike toimii")}else if(a==="down"){if((!document.hidden||window.naviOn)&&(!tx||tailT)){key();mine=tx}text("Mikrofonin painike: painettu")}}}};
  const lost=(n,why)=>{if(n!==turn)return;if(linked||why)note(linked?"katkesi":String(why).slice(0,120));if(linked)brokeAt=performance.now();linked=false;stop=null;up();text("Mikrofonin painike katosi, yritetään uudelleen");later(n,Math.min(30000,3000*2**tries++))};
  // mikrofoni voi olla toisen puhelimen käytössä: yritetään vain, kun tällä laitteella kuunnellaan, ja yhä harvemmin
  let tries=0;
  const later=(n,ms)=>{clearTimeout(retryT);retryT=setTimeout(async()=>{if(n!==turn||linked)return;if(!listening||document.hidden&&!window.naviOn){later(n,1000);return}
    if(kind==="spp"){const l=await navigator.serial.getPorts().catch(()=>[]);if(l.length>1)port=l[(l.indexOf(port)+1)%l.length]}if(n===turn)again()},ms)};
  // mikrofoni tuli puhelimen luetteloon: yritetään heti
  if(navigator.mediaDevices)navigator.mediaDevices.addEventListener("devicechange",()=>{if(kind&&!linked&&!window.LbkApp&&tries>1){tries=0;later(turn,1500)}});   // toinen sallittu mikrofoni voi olla se, joka on nyt päällä
  async function serial(port,n){await port.open({baudRate:9600});if(n!==turn){port.close().catch(()=>{});return}
    const r=port.readable.getReader(),got=reader();linked=true;tries=0;note("yhdistetty spp");if(port.setSignals)port.setSignals({dataTerminalReady:true,requestToSend:true}).catch(()=>{});stop=()=>r.cancel().catch(()=>{});text("Yhteys auki, paina PTT:tä kokeeksi");
    try{for(;;){const {value,done}=await r.read();if(done)break;if(n===turn)got(value)}}catch(_){}
    try{r.releaseLock()}catch(_){}await port.close().catch(()=>{});lost(n)}
  let port=null,dev=null;
  async function ble(d,n){const srv=await d.gatt.connect();if(n!==turn){srv.disconnect();return}
    const c=await(await srv.getPrimaryService(0xffe0)).getCharacteristic(0xffe1),got=reader();
    const on=()=>{if(n===turn)got(new Uint8Array(c.value.buffer,c.value.byteOffset,c.value.byteLength))},gone=()=>{c.removeEventListener("characteristicvaluechanged",on);d.removeEventListener("gattserverdisconnected",gone);lost(n)};
    c.addEventListener("characteristicvaluechanged",on);d.addEventListener("gattserverdisconnected",gone);await c.startNotifications();if(n!==turn){srv.disconnect();return}stop=()=>srv.disconnect();linked=true;tries=0;note("yhdistetty ble "+d.name);text("Yhteys auki, paina PTT:tä kokeeksi")}
  async function again(){const n=turn;try{if(kind==="spp"&&port)await serial(port,n);else if(kind==="ble"&&dev)await ble(dev,n)}catch(e){lost(n,e)}}
  function off(){turn++;clearTimeout(retryT);up();if(stop)stop();stop=null;kind=null;linked=false;delete P.bt;keep();text("")}
  let pick=async k=>{if(kind){const same=kind===k&&linked;off();if(same){homeMic().catch(()=>{});return}}   // painike on jo käytössä: pois; muuten valitaan mikrofoni uudelleen
    const api=k==="spp"?navigator.serial:navigator.bluetooth;if(!api){toast(T("Tämä selain ei tue painiketta. Päivitä Chrome."));return}
    try{if(k==="spp")port=await api.requestPort({filters:[{bluetoothServiceClassId:SPP}]});
      else dev=await api.requestDevice({filters:["B0","PTT","Inrico"].map(namePrefix=>({namePrefix})),optionalServices:[0xffe0]})}
    catch(e){note(e.name);if(e.name!=="NotFoundError")toast(T("Yhdistäminen ei onnistunut: ")+e.message);else toast(T("Mikrofonia ei valittu"));return}
    if(P.mic&&!/bluetooth/i.test(P.mic))delete P.mic;   // painikkeen valinta tuo myös sen mikrofonin käyttöön
    turn++;kind=k;P.bt=k;keep();unknown=0;tries=0;text("Yhdistetään mikrofonin painikkeeseen");again()};
  // LBKREMOTE-sovelluksessa yhteyden hoitaa sovellus, ja sivu saa siltä tilan ja tavut
  let appRead=null;
  if(window.LbkApp){btn.ble.hidden=true;pick=async()=>{if(kind&&linked){off();LbkApp.btOff();homeMic().catch(()=>{});return}LbkApp.btPick()};
    window.appBt=s=>{if(s==="wait"){if(P.mic&&!/bluetooth/i.test(P.mic))delete P.mic;clearTimeout(retryT);up();turn++;kind="spp";linked=false;P.bt="app";keep();unknown=0;appRead=reader();text("Yhdistetään mikrofonin painikkeeseen")}
      else if(kind&&s==="linked"){linked=true;appRead=reader();note("yhdistetty sovellus");text("Yhteys auki, paina PTT:tä kokeeksi")}
      else if(kind){up();if(linked){brokeAt=performance.now();note("katkesi")}linked=false;text("Mikrofonin painike katosi, yritetään uudelleen")}};
    // muut reitit (kuulokekomento, mediapainike): kirjataan lokiin, ja tuttu +PTT-teksti toimii niidenkin kautta
    let seen=0;const hunt=$("btHunt");hunt.hidden=!LbkApp.btHunt;hunt.onclick=()=>{if(!tx)LbkApp.btHunt()};
    window.appEvent=(k,s)=>{if(k==="koe"){note("koe "+s);txt($("btWay"),s==="loppu"?T("Painiketta ei löytynyt."):s.startsWith("loytyi")?T("Painike löytyi!"):T("Paina PTT:tä noin sekunnin välein. Kokeillaan tapaa")+" "+s);return}
      if(!kind)return;if(seen++<80)note(k+" "+s);if(k==="komento"&&appRead&&/PTT/.test(s)){const m=s.replace(/[^A-Z0-9+=]/gi,"").match(/\+PTTS?=+([PR])/);if(m)appRead([...("+PTT="+m[1])].map(c=>c.charCodeAt(0)))}};
    window.appBytes=b=>{if(kind&&appRead)appRead(b)};
    if(P.bt)LbkApp.btResume()}
  btn.spp.onclick=()=>pick("spp");btn.ble.onclick=()=>pick("ble");
  // kerran sallittu mikrofoni yhdistyy itsestään, kun sivu avataan
  if(!window.LbkApp&&P.bt==="spp"&&navigator.serial)navigator.serial.getPorts().then(l=>{if(!kind&&l.length){port=l[0];turn++;kind="spp";text("Yhdistetään mikrofonin painikkeeseen");later(turn,0)}}).catch(()=>{});
  addEventListener("pagehide",()=>{if(stop)stop()});
}
