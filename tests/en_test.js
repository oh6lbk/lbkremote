// Jokaisella näkyvällä suomenkielisellä tekstillä on englanninkielinen vastine
const fs=require("fs"),a=require("assert"),EN=require("../web/en.js"),read=f=>fs.readFileSync(__dirname+"/../"+f,"utf8"),miss=new Set();
const need=s=>{s=s.trim();if(/[a-zåäö]{3}/i.test(s)&&!EN[s]&&!EN[s+" "]&&!/^cd ~/.test(s)&&!["aria-label","connected","LBKREMOTE","REMOTE","LBK","SPLIT","MHz","PTT","RIT","RIT 0","Notch","AGC","PIN","CW","DX","1750","ABC"].includes(s))miss.add(s)};
const html=read("web/index.html").replace(/[\s\S]*<body>/,"").replace(/<script[^]*?<\/script>/g,"");
for(const m of html.matchAll(/>([^<>]+)</g))need(m[1]);for(const m of html.matchAll(/aria-label="([^"]+)"/g))need(m[1]);
const js=read("web/app.js")+read("web/extra.js")+read("web/mic.js")+read("web/setup.js")+read("web/more.js")+read("web/type.js")+read("web/rig.js")+read("web/easy.js").replace(/need=!live\?[^;]*;/,x=>"T("+x.slice(5,-1)+");").replace(/(?:level\(|arrow\(-?1,".",)("[^"]+")/g,"T($1);(")+read("web/phone.js")+read("web/views.js")+read("web/appkit.js").replace(/VOL=(\[\[[^;]*\]\]);/,(_,x)=>x.replace(/,("[^"]+")\]/g,",T($1)]"))+read("web/wire.js").replace(/:"(?!hold|tap)([^"]+)"(?=[,}])/g,":T(\"$1\")")+read("web/navi.js").replace(/\bgo\("/g,"T(\"").replace(/",(?:true|false)\)/g,"\")").replace(/\["(?:off|tx|rx)",("[^"]+")\]/g,"T($1)")+read("web/btptt.js").replace(/\btext\(/g,"T(");
for(const m of js.matchAll(/\bT\(/g)){let d=1,i=m.index+2,s="";while(d){const c=js[i++];if(c==='"'){const e=js.indexOf('"',i);s+='"'+js.slice(i,e)+'"';i=e+1;continue}if(c==="(")d++;if(c===")")d--;s+=c}for(const q of s.matchAll(/"([^"]*)"/g))need(q[1])}
for(const m of (read("lbk/server.py")+read("lbk/radio.py")).matchAll(/(?:'t': |return )'([A-ZÄÖ][^']+)'/g))need(m[1]);
a.deepStrictEqual([...miss],[]);
// lähettämättä jäänyt käännös: suomenkielinen ilmoitus ilman T-funktiota
for(const m of js.matchAll(/(toast|confirm|prompt)\((["`])/g))a.fail("ilman käännöstä: "+js.substr(m.index,60));
console.log("OK en "+Object.keys(EN).length);
// jokainen sivun tiedosto on ehjää JavaScriptiä
for(const f of fs.readdirSync(__dirname+"/../web").filter(f=>f.endsWith(".js")))new(require("vm").Script)(read("web/"+f),{filename:f});
