const a=require("assert"),C=require("../web/cw.js"),w=n=>new Promise(r=>setTimeout(r,n)),D=60;
const run=()=>{const s=[];return[C.make({dot:()=>D,tone(){},send:c=>s.push(c)}),s]};
{const t=require("fs").readFileSync(__dirname+"/../lbk/civ.py","utf8").match(/MORSE = \{([^}]*)\}/)[1],m=[...t.matchAll(/'([.-]+)': '([^']+)'/g)];a.ok(m.length>45);for(const[,c,s]of m)a.strictEqual(C.sign(c),s,c);a.strictEqual(C.sign("........"),"........")}   // sama taulukko kuin radiolla
(async()=>{await Promise.all([
 (async()=>{const[k,s]=run();k.paddle("-",true);await w(20);k.paddle(".",true);await w(D*10.6);k.paddle(".",false);k.paddle("-",false);await w(D*14);a.deepStrictEqual(s,["-.-."," "])})(),   // C puristamalla
 (async()=>{const[k,s]=run();k.paddle(".",true);await w(D*4.5);k.paddle(".",false);await w(D*4);k.paddle("-",true);await w(20);k.paddle("-",false);await w(D*12);a.deepStrictEqual(s,["...","-"," "])})(),
 (async()=>{const[k,s]=run();k.paddle(".",true);await w(10);k.paddle(".",false);k.paddle("-",true);await w(10);k.paddle("-",false);await w(D*12);a.deepStrictEqual(s,[".-"," "])})(),   // muisti
 (async()=>{const[k,s]=run();for(let i=0;i<4;i++){k.paddle(i%2?".":"-",true);await w(15);k.paddle(i%2?".":"-",false);await w(D*(i%2?1:3)+D*2.7)}await w(D*9);a.deepStrictEqual(s,["-",".","-","."," "])})(),   // kirjaimet normaalivälein
 (async()=>{const[k,s]=run();k.paddle("-",true);await w(D*5);k.paddle("-",false);k.paddle(".",true);await w(D*2.5);k.paddle(".",false);k.paddle("-",true);await w(D*2);k.paddle("-",false);await w(D*14);a.deepStrictEqual(s,["--.-"," "])})(),   // painallus elementtien välissä ei unohdu
 (async()=>{const[k,s]=run();for(const d of [3,1,3]){k.straight(true);await w(D*d);k.straight(false);await w(D)}await w(D*8);a.deepStrictEqual(s,["-.-"," "])})(),
 (async()=>{const[k,s]=run();k.straight(true,1000);await w(D*4);k.straight(false,1000+D);await w(D*9);a.deepStrictEqual(s,["."," "])})(),   // jumittava näyttö
 (async()=>{const d=[],k=C.make({dot:()=>D,tone:(on,ms)=>on&&d.push(ms),send(){}});k.paddle(".",true);await w(5);k.paddle(".",false);k.paddle("-",true);await w(5);k.paddle("-",false);await w(D*8);a.deepStrictEqual(d,[D,D*3])})(),
 (async()=>{const[k,s]=run();k.paddle("-",true);await w(50);k.stop();await w(D*12);a.deepStrictEqual(s,[]);a.ok(!k.active())})()]);
console.log("OK cw")})().catch(e=>{console.error(e.message);process.exit(1)});
