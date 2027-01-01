"use strict";
// ---------- radion asetusten tarkistus: kertoo, mitä puuttuu, ja korjaa radion valikon käyttäjän luvalla ----------
const NEED={c_out:["ACC/USB Output Select",0],c_mod:["DATA OFF MOD",3,4],c_use:["USB Function",0],c_send:["USB SEND",0],c_cw:["USB Keying (CW)",0],c_rtty:["USB Keying (RTTY)",0]};
let laterFor="",checking=0,told="";      // told: tarkistuksen tulos, näkyy kunnes se kuitataan
function setupNow(){
  if(!own)return null;
  const wrong=Object.keys(NEED).filter(k=>st[k]!==undefined&&!NEED[k].includes(st[k]));
  if(!st.link)return st.why==="cable"?{id:"cable",t:[T("Radiota ei löydy."),T("Kytke radion USB-kaapeli Raspberryyn tai tietokoneeseen, jossa ohjelma on. Tämä ilmoitus häviää, kun radio löytyy.")]}
    :st.why==="speed"?{id:"speed",t:[T("Radio löytyi, mutta kaapelin nopeus on väärä."),MENU()]}
    :st.why==="silent"?{id:"silent",t:[T("Radio ei vastaa."),T("Kytke radioon virta. Jos se on jo päällä, tarkista asetus:"),MENU()]}:null;
  if(st.c_port===0)return{id:"port",t:[T("Radiossa on yksi asetus, jonka voi vaihtaa vain radiosta:"),MENU()]};
  if(wrong.length)return{id:wrong.join(),fix:true,t:[T("Radiossa on asetuksia, jotka estävät etäkäyttöä:"),wrong.map(k=>NEED[k][0]).join(", "),
    wrong.includes("c_mod")?T("Korjauksen jälkeen radio ottaa puheen puhelimesta. Radion oma mikrofoni toimii taas, kun vaihdat DATA OFF MODin takaisin."):""]};
  return null}
const MENU=()=>T("Radiosta: MENU → SET → Connectors → CI-V")+"\nCI-V USB Port: Unlink from [REMOTE]\nCI-V USB Baud Rate: 115200";
const setupLog=s=>send("cwlog","asetukset: "+s+", radio "+[own,st.link,tx].join());
function showSetup(){let s=setupNow();
  if(checking&&Date.now()>checking){checking=0;told=s?"":T(own&&st.link?"Radion asetukset ovat kunnossa":"Ota ensin radio käyttöön");setupLog("tulos "+(s?s.id:told))}
  if(s)told="";else if(told)s={id:"told",t:[told]};
  const on=!!s&&s.id!==laterFor&&!tx;$("fix").hidden=!on;if(!s&&own&&st.link)laterFor="";
  txt($("fixNo"),T(told?"Selvä":"Ei nyt"));
  if(on){txt($("fixTxt"),s.t.filter(Boolean).join("\n"));$("fixBtn").hidden=!s.fix}}
$("fixBtn").onclick=()=>{if(!tx)send("setfix")};
$("fixNo").onclick=()=>{if(told){told="";showSetup();return}const s=setupNow();laterFor=s?s.id:"";showSetup()};
$("setupBtn").onclick=()=>{laterFor="";told=T("Tarkistetaan…");send("setup");checking=Date.now()+1500;showSetup();setupLog("painettu")};
$("callBtn").onclick=()=>{const v=prompt(T("Kutsumerkki"),$("call").textContent==="LBKREMOTE"?"":$("call").textContent);if(v!==null)send("call",v)};
onExtra.call=m=>{$("call").textContent=m.call||"LBKREMOTE"};
setInterval(showSetup,500);
