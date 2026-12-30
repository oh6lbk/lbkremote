// Bluetooth-mikrofonin painikkeen viestit
const a=require("assert"),{PttText,PttHold}=require("../web/btptt.js"),b=s=>Buffer.from(s,"latin1");
let p=new PttText();a.deepStrictEqual(p.feed(b("+PTT=P\r\n")),[true]);a.deepStrictEqual(p.feed(b("+PTT=R")),[false]);
a.deepStrictEqual([...p.feed(b("+PT")),...p.feed(b("T=")),...p.feed(b("P"))],[true]);a.deepStrictEqual(p.feed(b("+PTT=R+PTT=P")),[false,true]);
a.deepStrictEqual(p.feed(b("+SOS=P\r\nroskaa+PTT=X")),[]);a.deepStrictEqual([...p.feed([1]),...p.feed([0])],[true,false]);
const h=new PttHold();a.deepStrictEqual([h.step(true,0),h.step(true,1000),h.step(true,2000),h.step(false,2500),h.step(true,2600),h.step(true,9000),h.step(false,9100),h.step(false,9200)],["down","","","up","down","down","up","up"]);
console.log("OK btptt");
