import assert from 'node:assert/strict';

const PILASTERS_ANCHOR = `function pilasters(c){
 const {s,H,id,box}=c;
 for(const span of free(c,0,H)){
  if(span[1]-span[0]<.55*s)continue;
  repeat(span,2.4*s,x=>{
   const strip=(r,y,t,d)=>box(x-r*s,x+r*s,[y,t],d);
   if(id===5)strip(.175,.25*s,H-.25*s,.04);
   if(id===6){
    strip(.225,0,.1*s,.1);
    strip(.20,.1*s,.25*s,.07);
   }
   if(id===7){
    strip(.19,H-.25*s,H-.17*s,.06);
    strip(.21,H-.17*s,H-.09*s,.08);
    strip(.225,H-.09*s,H,.11);
   }
  });
 }
}`;

const PILASTERS_REPLACEMENT = `function gf826PilasterActive(c){
 const link=c.h?.c?.gf824?.link;
 return link?.pilaster===true&&Array.isArray(link.walls)&&link.walls.includes(c.w.index);
}
function gf826OldSpans(c,y,t){
 if(!gf826PilasterActive(c))return null;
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
function gf826MatchSpan(span,curSpans,oldSpans){
 if(!oldSpans)return null;
 const hit=([a,b],[oa,ob])=>Math.min(b,ob)>Math.max(a,oa)+eps;
 const matches=oldSpans.filter(os=>hit(span,os));
 if(matches.length!==1)return null;
 const old=matches[0];
 return curSpans.filter(cs=>hit(cs,old)).length===1?old:null;
}
function gf826PilasterPlan(span,curSpans,oldSpans,s){
 const curW=span[1]-span[0],pitch=2.4*s,minPier=.55*s,maxW=.45*s,clearance=.10*s;
 const old=gf826MatchSpan(span,curSpans,oldSpans);
 if(old){
  const oldW=old[1]-old[0];
  if(oldW>=minPier){
   const oldCount=Math.max(1,Math.floor(oldW/pitch));
   const kRaw=curW>=minPier?1:(curW-clearance)/maxW;
   if(kRaw>=.8-eps){
    const k=Math.min(1,Math.max(.8,kRaw));
    const step=curW/oldCount,oldStep=oldW/oldCount;
    const stockCount=Math.max(1,Math.floor(curW/pitch));
    const stepOk=oldCount===stockCount
     ||(Math.abs(step-oldStep)<=.2*oldStep+eps&&Math.abs(step-pitch)<=.2*pitch+eps);
    if(stepOk&&step>=maxW*k+clearance-eps)return {count:oldCount,step,k};
   }
  }
 }
 if(curW<minPier)return null;
 const count=Math.max(1,Math.floor(curW/pitch));
 return {count,step:curW/count,k:1};
}
function pilasters(c){
 const {s,H,id,box}=c;
 const curSpans=free(c,0,H),oldSpans=gf826OldSpans(c,0,H);
 for(const span of curSpans){
  const plan=gf826PilasterPlan(span,curSpans,oldSpans,s);
  if(!plan)continue;
  const {count,step,k}=plan;
  for(let i=0;i<count;i++){
   const x=span[0]+step*(i+.5);
   const strip=(r,y,t,d)=>box(x-r*s*k,x+r*s*k,[y,t],d);
   if(id===5)strip(.175,.25*s,H-.25*s,.04);
   if(id===6){
    strip(.225,0,.1*s,.1);
    strip(.20,.1*s,.25*s,.07);
   }
   if(id===7){
    strip(.19,H-.25*s,H-.17*s,.06);
    strip(.21,H-.17*s,H-.09*s,.08);
    strip(.225,H-.09*s,H,.11);
   }
  }
 }
}`;

export function patchPilaster(source) {
  assert(typeof source === 'string' && source.length > 0, 'wall21 source must be non-empty string');
  assert.equal(source.split(PILASTERS_ANCHOR).length, 2, 'GF8.26 expects one pilasters(c) block');
  return source.replace(PILASTERS_ANCHOR, PILASTERS_REPLACEMENT);
}
