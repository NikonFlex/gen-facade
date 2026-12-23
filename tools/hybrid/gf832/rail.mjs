import assert from 'node:assert/strict';

const GUARD_ANCHOR = `function guard({h,d,b,s,o,slab,add}){
 const floor=Math.floor(b/h.c.level)*h.c.level;
 if(!floor||b-floor>.6)return;
 const a=d.outer.width/2+.075*s,l=o.u-a,r=o.u+a;
 const low=floor+.1,high=floor+(h.r.rail??1.04),g=.043*s,z=.21*s;
 if(z<=frame.projection||high<=b+.25)return;
 for(const x of [l,r-g])slab(box(x,low,x+g,high),z,'metal');
 for(const y of [low,high-g])add(box(l,y,r,y+g),z,g,'metal');
 const n=Math.ceil((r-l)/(.118*s));
 for(const i of range(n+1)){
  const x=l+(r-l-g)*i/n;
  add(box(x,low+g,x+(i===0||i===n?g:g/2),high-g),z,g,'metal');
 }
}`;

const GUARD_REPLACEMENT = `function gf832RailCount(h,wall,opening,o,span,g,s){
 const stock=Math.ceil(span/(.118*s));
 const cfg=h.c?.gf824;
 if(cfg?.local32?.rail!==true||!Array.isArray(cfg.original))return stock;
 const entry=cfg.original.find(e=>Array.isArray(e)&&e[0]===wall&&e[1]===opening);
 if(!entry)return stock;
 const delta=o.width-entry[2],oldSpan=span-delta;
 if(!(delta>eps&&oldSpan>g+eps))return stock;
 const nOld=Math.ceil(oldSpan/(.118*s));
 if(nOld<1)return stock;
 const oldStep=(oldSpan-g)/nOld,newStep=(span-g)/nOld;
 const stepGrow=(newStep-oldStep)/oldStep,gapGrow=newStep-oldStep;
 return stepGrow<=.10+eps&&gapGrow<=.01+eps?nOld:stock;
}
function guard({h,d,b,s,o,slab,add,wall,opening}){
 const floor=Math.floor(b/h.c.level)*h.c.level;
 if(!floor||b-floor>.6)return;
 const a=d.outer.width/2+.075*s,l=o.u-a,r=o.u+a;
 const low=floor+.1,high=floor+(h.r.rail??1.04),g=.043*s,z=.21*s;
 if(z<=frame.projection||high<=b+.25)return;
 for(const x of [l,r-g])slab(box(x,low,x+g,high),z,'metal');
 for(const y of [low,high-g])add(box(l,y,r,y+g),z,g,'metal');
 const n=gf832RailCount(h,wall,opening,o,r-l,g,s);
 for(const i of range(n+1)){
  const x=l+(r-l-g)*i/n;
  add(box(x,low+g,x+(i===0||i===n?g:g/2),high-g),z,g,'metal');
 }
}`;

export function patchRail(source) {
  assert(typeof source === 'string' && source.length > 0, 'trim21 source must be non-empty string');
  assert(source.includes('wall,opening'), 'patchRail expects GF8.24+ patched trim21.mjs with wall,opening on kit');
  assert.equal(source.split(GUARD_ANCHOR).length, 2, 'GF8.32 expects one guard(...) block in trim21.mjs');
  return source.replace(GUARD_ANCHOR, GUARD_REPLACEMENT);
}
