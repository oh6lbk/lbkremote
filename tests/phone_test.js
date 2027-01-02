// Puhelu lukitsee lähetyksen, mutta langallinen mikrofoni ei saa näyttää puhelulta
const fs=require("fs"),vm=require("vm"),a=require("assert"),src=fs.readFileSync(__dirname+"/../web/phone.js","utf8");
function make(cord){const e={onclick:null,hidden:true},no=()=>{},sent=[];let over=0;
  const c=vm.createContext({onPhone:false,listening:false,mic:null,tx:false,ws:null,pc:null,still:null,document:{hidden:false,addEventListener:no},$:()=>e,T:s=>s,txt:no,drop:no,msgStop:no,recStop:no,tapeStop:no,cwEnd:no,typeEnd:no,unkey:no,show:no,call:no,swapMic:no,
    send:(k,v)=>sent.push([k,v]),setTimeout:no,clearTimeout:no,wirePlugged:()=>cord});c.window=c;c.LbkApp={callOver(){over++;c.appCall(false,"painettiin")}};
  vm.runInContext(src,c);return{c,sent,e,over:()=>over}}
{const m=make(true);m.c.appCall(true,"toinen mikrofoni");a.strictEqual(m.c.onPhone,false);a.strictEqual(m.over(),1);a.ok(!m.sent.some(x=>x[0]==="ptt"),"lähetys katkesi epäilystä");
  for(const w of ["soi","puhelu","soittoääni","jatkuu"]){m.c.appCall(true,w);a.strictEqual(m.c.onPhone,true,w);m.c.appCall(false,"3 s");a.strictEqual(m.c.onPhone,false)}}
{const m=make(false);m.c.appCall(true,"toinen mikrofoni");a.strictEqual(m.c.onPhone,true);m.e.onclick();a.strictEqual(m.c.onPhone,false);
  m.c.appCall(true,"toinen mikrofoni");a.strictEqual(m.c.onPhone,false,"ohitettu epäily toistui");m.c.appCall(true,"puhelu");a.strictEqual(m.c.onPhone,true)}
// oikean puhelun ohittaminen ei poista epäilyä käytöstä
{const m=make(false);m.c.appCall(true,"soi");m.e.onclick();m.c.appCall(true,"toinen mikrofoni");a.strictEqual(m.c.onPhone,true)}
console.log("OK phone");
