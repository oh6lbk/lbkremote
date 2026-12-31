"use strict";
// CW-avain: kaksi nappia (piste ja viiva, molemmat painettuna vuorotellen), bug (pisteet itsestään, viiva käsin) tai yksi nappi käsin.
// Valmis merkki annetaan pisteinä ja viivoina, sanaväli välilyöntinä. o: dot() ms, tone(päällä, kesto ms jos tiedossa), send(merkki), set/clear oma ajastin
(function(root){
function make(o){
  let code="",busy=false,last="",t=0,at=0,down=false,held={},memo={},auto=false,mark=false,since=0,bug=false;
  // auto: merkki alkoi vain siksi, että nappi oli yhä pohjassa toisen merkin jälkeen
  const now=o.now||(()=>performance.now()),set=o.set||((f,d)=>{t=setTimeout(f,d)}),clear=o.clear||(()=>clearTimeout(t)),later=(f,d)=>{clear();set(f,d)};
  function finish(wait,space){later(()=>{const c=code;code="";if(c)o.send(c);later(()=>o.send(" "),space)},wait)}
  function play(e,a){auto=!!a;mark=true;since=now();busy=true;last=e;memo[e]=false;code+=e;o.tone(true,o.dot()*(e==="-"?3:1));
    later(()=>{mark=false;o.tone(false);later(next,o.dot())},o.dot()*(e==="-"?3:1))}
  function dash(){clear();down=busy=true;memo["-"]=false;last="-";o.tone(true)}      // bug: viiva soi niin kauan kuin nappi on pohjassa
  function next(){busy=false;if(bug&&held["-"]){dash();return}
    const x=last==="."?"-":".",want=k=>held[k]||memo[k];
    if(want(x))play(x,!memo[x]);else if(want(last))play(last);else finish(o.dot()*(bug?1.4:1),o.dot()*(bug?3.6:4))}
  return{
    bug(on){bug=!!on},
    paddle(e,on){held[e]=on;
      if(bug){if(e==="-"&&!on&&down){down=false;o.tone(false);code+="-";later(next,o.dot())}
        else if(on&&busy)memo[e]=true;else if(on)e==="-"?dash():play(e);
        return}
      if(down)return;const same=busy&&mark&&auto&&e===last;
      if(!on){ // sormi nousi hetken myöhässä: juuri itsestään alkanut viiva perutaan
        if(same&&e==="-"&&now()-since<o.dot()*1.2){auto=mark=false;code=code.slice(0,-1);o.tone(false);later(next,o.dot()*.5)}
        return}
      if(same)auto=false;                 // painallus tarkoitti tätä jo alkanutta merkkiä, ei uutta
      else if(busy)memo[e]=true;else play(e)},
    straight(on,when=performance.now()){   // painalluksen oma aika: hidas näyttö ei venytä pistettä viivaksi
      if(on===down||on&&busy)return;down=on;
      if(on){clear();at=when;o.tone(true)}
      else{o.tone(false);code+=when-at<o.dot()*2?".":"-";finish(o.dot()*2.3,o.dot()*3)}},
    active:()=>busy||down||!!code,
    stop(){clear();if(busy||down)o.tone(false);code="";busy=down=auto=mark=false;held={};memo={}}}}
if(typeof module!=="undefined")module.exports={make};else root.Cw={make};
})(globalThis);
