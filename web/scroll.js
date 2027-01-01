"use strict";
// Vierityspalkki, josta voi vetää sormella, ja liukusäätimet, jotka eivät liiku vahingossa
{const bar=document.createElement("div"),knob=document.createElement("i");bar.id="sbar";bar.append(knob);bar.setAttribute("aria-hidden","true");$("app").append(bar);
  let p=null,id=null,y0,s0;
  const place=()=>{p=[...document.querySelectorAll(".panel.on,#rigP.on")].find(e=>e.clientHeight);if(!p){bar.hidden=true;return}
    const over=p.scrollHeight-p.clientHeight;if(over>4)p.classList.add("scr");else if(over<=0&&p.classList.contains("scr")&&p.lastElementChild.getBoundingClientRect().bottom<p.getBoundingClientRect().bottom-50)p.classList.remove("scr");
    bar.hidden=over<=4;if(bar.hidden)return;const r=p.getBoundingClientRect(),h=Math.max(44,r.height*r.height/p.scrollHeight);
    bar.style.top=r.top+"px";bar.style.left=r.right-26+"px";bar.style.height=r.height+"px";knob.style.height=h+"px";knob.style.transform=`translateY(${(r.height-h)*p.scrollTop/over}px)`};
  const move=e=>{const room=bar.clientHeight-knob.offsetHeight;if(room>0)p.scrollTop=s0+(e.clientY-y0)*(p.scrollHeight-p.clientHeight)/room;place()};
  bar.onpointerdown=e=>{if(!p)return;e.preventDefault();id=e.pointerId;try{bar.setPointerCapture(id)}catch(_){}const k=knob.getBoundingClientRect();y0=e.clientY;s0=p.scrollTop;
    if(e.clientY<k.top||e.clientY>k.bottom){y0=k.top+k.height/2;move(e);y0=e.clientY;s0=p.scrollTop}bar.classList.add("on")};
  bar.onpointermove=e=>{if(e.pointerId===id)move(e)};bar.onpointerup=bar.onpointercancel=()=>{id=null;bar.classList.remove("on")};
  document.addEventListener("scroll",place,true);addEventListener("resize",place);setInterval(place,250);place()}

// kosketusnäytöllä säädin liikkuu vain, kun sormea vedetään selvästi sivusuunnassa, eikä se koskaan hyppää sormen kohdalle
{let r=null,id,x0,y0,v0,go;const drop=()=>{if(r)r.parentNode.classList.remove("drag");r=null};
  document.addEventListener("pointerdown",e=>{drop();const l=e.pointerType!=="mouse"&&e.target.closest&&e.target.closest(".lv"),i=l&&l.querySelector("input[type=range]");if(!i||e.target.closest("button"))return;
    const b=i.getBoundingClientRect();if(e.clientX<b.left-8||e.clientX>b.right+8)return;r=i;id=e.pointerId;x0=e.clientX;y0=e.clientY;v0=+i.value;go=false});
  document.addEventListener("pointermove",e=>{if(!r||e.pointerId!==id)return;const dx=e.clientX-x0;
    if(!go){if(Math.abs(e.clientY-y0)>14){drop();return}if(Math.abs(dx)<12)return;go=true;x0=e.clientX;r.parentNode.classList.add("drag");try{r.parentNode.setPointerCapture(id)}catch(_){}return}
    const step=+r.step||1,v=Math.max(+r.min,Math.min(+r.max,Math.round((v0+dx/r.clientWidth*(r.max-r.min))/step)*step));if(v!==+r.value){r.value=v;r.dispatchEvent(new Event("input",{bubbles:true}))}});
  for(const n of ["pointerup","pointercancel"])document.addEventListener(n,drop)}
