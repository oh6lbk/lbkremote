const a=require("assert"),S=require("../web/scope.js");
a.strictEqual(S.shrink(0),1);a.ok(S.shrink(1)<S.shrink(.5));a.strictEqual(S.level(10,20),0);a.strictEqual(S.level(160,20),1);a.strictEqual(S.level(63,20,40),1);a.ok(S.level(43,20,40)===.5);
const p=new Float32Array(475).fill(20);p[237]=150;const c=S.columns({p,lo:0,hi:475,floor:20},0,475,100);a.strictEqual(c.indexOf(Math.max(...c)),50);
const z=new Float32Array(101),h=new Float32Array(101);h[75]=1;a.strictEqual(S.hit([{s:1,y:99,h:50,c:z},{s:.5,y:50,h:25,c:h}],100,200,125,30),150);a.strictEqual(S.hit([{s:1,y:99,h:50,c:z}],100,200,40,99),40);
console.log("OK scope");
