"use strict";
// Spektri ja vesiputous (2D tai 3D). Radion pisteet 0–160.
const Scope=(()=>{
  const DEPTH=40,COL=220,NEAR=1,FAR=.52,AMP=.6;
  const STOPS=[[0,2,5,26],[.08,8,22,110],[.18,10,90,250],[.3,0,215,240],[.42,40,235,90],[.56,250,240,40],[.7,255,140,20],[.84,255,35,30],[.95,255,190,170],[1,255,255,255]];
  const PAL=Array.from({length:256},(_,i)=>{const x=i/255;let k=1;while(STOPS[k][0]<x)k++;const a=STOPS[k-1],b=STOPS[k],u=(x-a[0])/(b[0]-a[0]);return [1,2,3].map(c=>Math.round(a[c]+(b[c]-a[c])*u))});
  const PIX=Uint32Array.from(PAL,([r,g,b])=>(255<<24|b<<16|g<<8|r)>>>0);
  // skaala pohjakohinasta bandin vahvimpaan asemaan: kohina jää tummaksi ja värit riittävät heikollakin bandilla
  const level=(v,floor,range=Math.max(45,120-floor))=>Math.max(0,Math.min(1,(v-floor-3)/range));
  // kaukana olevan rivin mitta (1 = edessä); d = 0…1
  const shrink=d=>1/(1/NEAR+d*(1/FAR-1/NEAR));
  function columns(row,lo,hi,n){const out=new Float32Array(n+1),q=row.p.length/(row.hi-row.lo),w=(hi-lo)/n;
    for(let c=0;c<=n;c++){const a=Math.floor((lo+(c-.5)*w-row.lo)*q),b=Math.max(a+1,Math.ceil((lo+(c+.5)*w-row.lo)*q));let m=0;
      for(let i=Math.max(a,0);i<Math.min(b,row.p.length);i++)m=Math.max(m,level(row.p[i],row.floor,row.range));out[c]=m}
    return out}
  // osuma 3D-kuvassa: lähin rivi, jonka harjan alle piste jää
  function hit(drawn,vx,W,x,y){let X=x;for(const r of drawn){X=vx+(x-vx)/r.s;if(X<0||X>W)continue;if(y>=r.y-r.h*r.c[Math.round(X/W*(r.c.length-1))])return X}return Math.max(0,Math.min(W,X))}

  function make(cv){
    const g=cv.getContext("2d"),fall=document.createElement("canvas"),fg=fall.getContext("2d");
    let rows=[],n=0,floor=20,drawn=[],three=false,peak=0,vfo=0,txf=0,pass=[0,0],marks=[],bg="#06141a",W=0,H=0,D=1,vx=0;
    const lo=()=>rows[0].lo,hi=()=>rows[0].hi,X=f=>(f-lo())/(hi()-lo())*W;
    const top=()=>Math.round(H*(three?.3:.42));
    function fit(){D=Math.min(2,devicePixelRatio||1);const w=Math.round(cv.clientWidth*D),h=Math.round(cv.clientHeight*D);
      if(w!==W||h!==H){W=cv.width=w;H=cv.height=h;fall.width=Math.max(1,w);fall.height=Math.max(1,h)}}
    function push(a,b,p){const s=Uint8Array.from(p).sort();floor+=(s[s.length*.4|0]-floor)*.1;peak=Math.max(s[s.length-3],peak-.2);const range=Math.max(40,Math.min(130,peak-floor-3)),old=rows[0];
      const same=old&&old.lo===a&&old.hi===b;
      const avg=same?Float32Array.from(p,(v,i)=>old.p[i]*.45+v*.55):Float32Array.from(p);
      const row={lo:a,hi:b,p:avg,floor,range};n++;
      if(old&&n%4&&same)rows[0]=row;else rows.unshift(row);
      if(rows.length>DEPTH)rows.length=DEPTH;
      fit();if(W&&!three)rain(old,row,p)}
    function rain(old,row,p){const h=H-top(),st=Math.max(1,Math.round(D));
      // viritys siirtää vanhaa kuvaa taajuuden mukana, leveyden vaihto venyttää sen
      const k=old?(old.hi-old.lo)/(row.hi-row.lo):1,x=old?(old.lo-row.lo)/(row.hi-row.lo)*W:0;
      if(old&&(k!==1||x)){const c=document.createElement("canvas");c.width=W;c.height=h;c.getContext("2d").drawImage(fall,0,0);fg.fillStyle=bg;fg.fillRect(0,0,W,H);fg.drawImage(c,0,0,W,h,x,0,W*k,h)}
      fg.drawImage(fall,0,0,W,h-st,0,st,W,h-st);
      const im=fg.createImageData(W,st),px=new Uint32Array(im.data.buffer);
      for(let i=0;i<W;i++){const c=PIX[Math.round(level(p[i*p.length/W|0],row.floor,row.range)*255)];for(let y=0;y<st;y++)px[y*W+i]=c}
      fg.putImageData(im,0,0)}
    function draw(){fit();g.fillStyle=bg;g.fillRect(0,0,W,H);if(!rows.length||!W)return;
      const T=top();three?hills(T):g.drawImage(fall,0,0,W,H-T,0,T,W,H-T);
      const a=X(vfo+pass[0]),b=X(vfo+pass[1]);g.fillStyle="rgba(79,224,176,.2)";g.fillRect(a,0,b-a,T);
      const r=rows[0],q=v=>T-2-level(v,r.floor,r.range)*(T-8*D);
      g.beginPath();g.moveTo(0,T);for(let i=0;i<r.p.length;i++)g.lineTo((i+.5)/r.p.length*W,q(r.p[i]));g.lineTo(W,T);g.closePath();const G=g.createLinearGradient(0,T-2,0,20*D);for(let i=0;i<=16;i++)G.addColorStop(i/16,`rgb(${PAL[Math.round(i/16*255)]})`);g.globalAlpha=.55;g.fillStyle=G;g.fill();g.globalAlpha=1;
      g.beginPath();for(let i=0;i<r.p.length;i++)g.lineTo((i+.5)/r.p.length*W,q(r.p[i]));g.strokeStyle="#fff3c4";g.lineWidth=1.2*D;g.stroke();
      const span=hi()-lo(),st=[1e3,2e3,5e3,1e4,2e4,5e4,1e5,2e5,5e5].find(s=>span/s<=5)||1e6;
      g.font=`${11*D}px system-ui`;g.fillStyle="rgba(6,20,26,.62)";g.fillRect(0,H-18*D,W,18*D);g.fillStyle="#d5e6e3";g.textAlign="center";
      for(let f=Math.ceil(lo()/st)*st;f<hi();f+=st){const x=X(f);g.fillRect(x,T-4*D,D,4*D);if(x>24*D&&x<W-24*D)g.fillText((f/1e6).toFixed(3),x,H-6*D)}
      if(txf){const x=X(txf);if(x>=0&&x<=W){g.fillStyle="#ffd84a";g.fillRect(x-D*.75,0,D*1.5,three?T:H);if(three)floorLine(x,T);g.textAlign=x>W-30*D?"right":"left";g.fillText("TX",x+(x>W-30*D?-4:4)*D,12*D)}}
      labels(T);
      const x=X(vfo);if(x>=0&&x<=W){g.fillStyle="#ff6a5c";g.fillRect(x-D*.75,0,D*1.5,H)}}
    // toinen taajuus 3D-kuvan lattialla: viiva kulkee samaan suuntaan kuin signaalien harjat
    function floorLine(x,T){const h=H-T,y=H-20*D,far=y-(h-h*AMP*.62-20*D);g.strokeStyle=g.fillStyle;g.lineWidth=1.5*D;g.beginPath();g.moveTo(x,y);g.lineTo(vx+(x-vx)*FAR,far);g.stroke()}
    // DX-kutsut spektrin yläosaan enintään kahdelle riville; päällekkäin menevät jäävät pois
    function labels(T){const end=[-1,-1];g.font=`600 ${10.5*D}px system-ui`;g.textAlign="left";for(const m of marks){const x=X(m.f);if(x<0||x>W)continue;const w=g.measureText(m.c).width,a=Math.max(0,Math.min(W-w-4*D,x-w/2)),k=end.findIndex(e=>a>e);if(k<0)continue;end[k]=a+w+7*D;const y=(12+k*14)*D;g.fillStyle="rgba(143,176,176,.5)";g.fillRect(x,y+3*D,D,T-y-3*D);g.fillStyle="rgba(6,20,26,.8)";g.fillRect(a-2*D,y-10*D,w+4*D,13*D);g.fillStyle="#9fd8ff";g.fillText(m.c,a,y)}}
    function hills(T){const h=H-T,A=h*AMP;vx=Math.max(0,Math.min(W,X(vfo)));drawn=[];const f=(n%4+1)/4;
      rows.forEach((r,j)=>{const s=shrink(Math.min(1,(j?j-1+f:0)/(DEPTH-1)));if(r.hi<=lo()||r.lo>=hi())return;
        drawn.push({s,y:H-20*D-(h-A*.62-20*D)*(1-s)/(1-FAR),h:A*s,c:columns(r,lo(),hi(),COL)})});
      const mk=k=>{const q=g.createLinearGradient(0,0,0,-A);for(let i=0;i<=16;i++)q.addColorStop(i/16,`rgb(${PAL[Math.round(i/16*255)].map(v=>v*k|0)})`);return q},body=mk(.8),edge=mk(1);
      for(let j=drawn.length-1;j>=0;j--){const r=drawn[j],x=c=>vx+(c/COL*W-vx)*r.s;g.setTransform(1,0,0,r.s,0,r.y);g.beginPath();
        for(let c=0;c<=COL;c++)g.lineTo(x(c),-A*r.c[c]);g.strokeStyle=edge;g.lineWidth=1.3*D;g.stroke();g.lineTo(x(COL),3);g.lineTo(x(0),3);g.closePath();g.fillStyle=body;g.fill()}
      g.setTransform(1,0,0,1,0,0)}
    return {push,draw,clear(){rows=[];fg.clearRect(0,0,W,H);draw()},
      set three(v){three=v;fg.fillStyle=bg;fg.fillRect(0,0,W,H)},get three(){return three},
      tune(f,p,t){vfo=f;pass=p;txf=t||0},set bg(c){if(c!==bg){bg=c;fg.fillStyle=bg;fg.fillRect(0,0,W,H)}},set marks(l){marks=l.slice().sort((a,b)=>a.f-b.f)},range:()=>rows.length?hi()-lo():0,
      at(x,y){if(!rows.length)return 0;x*=D;y*=D;if(three&&y>top())x=hit(drawn,vx,W,x,y);return lo()+x/W*(hi()-lo())}}}
  return {make,level,columns,shrink,hit,DEPTH}})();
if(typeof module!=="undefined")module.exports=Scope;
