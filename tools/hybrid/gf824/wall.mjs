import assert from 'node:assert/strict';

const REPEAT_ANCHOR = `function repeat([a,b],pitch,draw){
 const count=Math.max(1,Math.floor((b-a)/pitch)),step=(b-a)/count;
 for(let i=0;i<count;i++)draw(a+step*(i+.5),step,i);
}`;

const PANELS_ANCHOR = `  for(const span of free(c,y,t)){
   const width=span[1]-span[0];
   if(id===13){
    if(width>=.36*s)repeat(span,.12*s,x=>box(x-.028*s,x+.028*s,[y,t],.085));
   }else if(width>=.85*s)repeat(span,1.4*s,(...bay)=>draw(c,bay,[y,t]));
  }`;

const EAVES_ANCHOR = ` for(const span of free(c,H-.5*s,H)){
  if(span[1]-span[0]<.4*s)continue;
  if(id===18){
   repeat(span,.255*s,(x,pitch)=>{
    brick(c,x,y-.085*s);
    const r=(pitch-.015*s)/2;
    box(x-r,x+r,[y-.27*s,y-.1*s],.024);
    box(x-.06*s,x+.06*s,[y-.255*s,y-.115*s],.055,.024);
   });
   continue;
  }
  repeat(span,.85*s,x=>{
   if(id===17)return box(x-.09*s,x+.09*s,[y-.24*s,y],.245);
   box(x-.17*s,x+.17*s,[y-.09*s,y],.215);
   add([[-.055,-.45],[.055,-.45],[.13,-.09],[-.13,-.09]].map(([u,v])=>[x+s*u,y+s*v]),.135);
  });
 }`;

const HELPERS = `function gf824Active(c){
 const cfg=c.h?.c?.gf824;
 return cfg?.spacing===true&&Array.isArray(cfg.walls)&&cfg.walls.includes(c.w.index);
}
function gf824OldSpans(c,y,t){
 if(!gf824Active(c))return null;
 const {h,w,s,L}=c,cuts=exclusions(h,w,s),items=h.metrics?.details?.[w.index]?.items;
 const orig=new Map();
 for(const entry of h.c.gf824.original??[]){
  if(Array.isArray(entry)&&entry[0]===w.index)orig.set(entry[1],entry[2]);
 }
 for(const [i,o] of w.openings.entries()){
  const outer=items?.[i]?.outer??o;
  const width=orig.has(i)?Math.max(0,outer.width-(o.width-orig.get(i))):outer.width;
  cuts.push([outer.u-width/2-gap,outer.u+width/2+gap,outer.b-gap,outer.t+gap]);
 }
 cuts.sort((a,b)=>a[0]-b[0]);
 return free({cuts,L},y,t);
}
function gf824Match(span,curSpans,oldSpans){
 if(!oldSpans)return null;
 const hit=([a,b],[oa,ob])=>Math.min(b,ob)>Math.max(a,oa)+eps;
 const matches=oldSpans.filter(os=>hit(span,os));
 if(matches.length!==1)return null;
 const old=matches[0];
 return curSpans.filter(cs=>hit(cs,old)).length===1?old:null;
}
function gf824Repeat(span,curSpans,oldSpans,pitch,minSpan,elemWidth,draw){
 const curW=span[1]-span[0],old=gf824Match(span,curSpans,oldSpans);
 if(old){
  const oldW=old[1]-old[0];
  if(oldW>=minSpan){
   const count=Math.max(1,Math.floor(oldW/pitch)),oldStep=oldW/count,step=curW/count;
   const okPitch=Math.abs(step-oldStep)<=.2*oldStep+eps&&Math.abs(step-pitch)<=.2*pitch+eps;
   if(okPitch&&step>=elemWidth+gap-eps){
    for(let i=0;i<count;i++)draw(span[0]+step*(i+.5),step,i);
    return;
   }
  }
 }
 repeat(span,pitch,draw);
}`;

const PANELS_REPLACEMENT = `  const curSpans=free(c,y,t),oldSpans=id===13?gf824OldSpans(c,y,t):null;
  for(const span of curSpans){
   const width=span[1]-span[0];
   if(id===13){
    if(width>=.36*s)gf824Repeat(span,curSpans,oldSpans,.12*s,.36*s,.056*s,x=>box(x-.028*s,x+.028*s,[y,t],.085));
   }else if(width>=.85*s)repeat(span,1.4*s,(...bay)=>draw(c,bay,[y,t]));
  }`;

const EAVES_REPLACEMENT = ` const curSpans=free(c,H-.5*s,H),oldSpans=id===17?gf824OldSpans(c,H-.5*s,H):null;
 for(const span of curSpans){
  if(span[1]-span[0]<.4*s)continue;
  if(id===18){
   repeat(span,.255*s,(x,pitch)=>{
    brick(c,x,y-.085*s);
    const r=(pitch-.015*s)/2;
    box(x-r,x+r,[y-.27*s,y-.1*s],.024);
    box(x-.06*s,x+.06*s,[y-.255*s,y-.115*s],.055,.024);
   });
   continue;
  }
  if(id===17){
   gf824Repeat(span,curSpans,oldSpans,.85*s,.4*s,.18*s,x=>box(x-.09*s,x+.09*s,[y-.24*s,y],.245));
   continue;
  }
  repeat(span,.85*s,x=>{
   box(x-.17*s,x+.17*s,[y-.09*s,y],.215);
   add([[-.055,-.45],[.055,-.45],[.13,-.09],[-.13,-.09]].map(([u,v])=>[x+s*u,y+s*v]),.135);
  });
 }`;

function replaceOnce(source, anchor, replacement) {
  assert.equal(source.split(anchor).length, 2, `GF8.24 expects one occurrence of anchor: ${anchor.slice(0, 40)}`);
  return source.replace(anchor, replacement);
}

export function patchWall(source) {
  assert(typeof source === 'string' && source.length > 0, 'wall21 source must be non-empty string');
  let out = replaceOnce(source, REPEAT_ANCHOR, `${REPEAT_ANCHOR}\n${HELPERS}`);
  out = replaceOnce(out, PANELS_ANCHOR, PANELS_REPLACEMENT);
  out = replaceOnce(out, EAVES_ANCHOR, EAVES_REPLACEMENT);
  return out;
}
