import {hex,rect,validScale} from './primitives21.mjs';
// Exterior additions to the 0.20 × 0.14 m edge in shade.finishBoxes.
// Distances at shared interfaces stay fixed even if siblings have different scales.
export const ids=Object.freeze([109,110,111,112,113,114,115,116,117,118,119,121,127,128,129,130]);
const eps=1e-8,edge=.1,face=.42,lip=.45,rake=.34;
const between=(a,b,t)=>a+(b-a)*t;

function subtract(runs,x,y){
 return runs.flatMap(([a,b])=>[[a,Math.min(x,b)],[Math.max(y,a),b]]).filter(([a,b])=>b-a>eps);
}

function coordinates(w){
 const [x,y]=w.start,L=w.length,dx=(w.end[0]-x)/L,dy=(w.end[1]-y)/L;
 return ([a,b])=>[(a-x)*dx+(b-y)*dy,(a-x)*dy-(b-y)*dx];
}

// Reserve the neighbouring edge's entire possible reach, including stacks.
// Clip long oblique edges in local depth before projecting them onto u.
function clearRuns(h,w){
 const local=coordinates(w),L=w.length;
 const reach=.8;
 let runs=[[0,L]];
 for(const other of h.walls){
  if(other.index===w.index)continue;
  const [a,p]=local(other.start),[b,q]=local(other.end);
  const adjacent=(Math.abs(p)<eps&&(Math.abs(a)<eps||Math.abs(a-L)<eps))||
   (Math.abs(q)<eps&&(Math.abs(b)<eps||Math.abs(b-L)<eps));
  if(adjacent&&Math.max(p,q)<=eps)continue;
  if(Math.max(p,q)<-reach||Math.min(p,q)>2*reach)continue;
  let u=a,v=b;
  if(Math.abs(q-p)>eps){
   const t=(-reach-p)/(q-p),s=(2*reach-p)/(q-p);
   u=between(a,b,Math.max(0,Math.min(t,s)));
   v=between(a,b,Math.min(1,Math.max(t,s)));
  }
  runs=subtract(runs,Math.min(u,v)-reach,Math.max(u,v)+reach);
 }
 if(w.join)runs=subtract(runs,w.join.from-reach,w.join.to+reach);
 return runs.filter(([a,b])=>b-a>=1);
}

function freeAxis(h,w,a,b,r,target){
 let slots=[[a+.08,b-.08]];
 const avoid=(u,width)=>{slots=subtract(slots,u-width/2-.08,u+width/2+.08)};
 for(const o of w.openings)avoid(o.u,o.width);
 const local=coordinates(w);
 for(const d of h.decks??[]){
  const points=d.pts.map(local);
  if(points.every(([,z])=>z<-.08)||points.every(([,z])=>z>.88))continue;
  const us=points.map(([u])=>u);
  slots=subtract(slots,Math.min(...us)-.08,Math.max(...us)+.08);
 }
 for(const item of h.metrics?.details?.[w.index]?.items??[])
  for(const p of item.parts)avoid(p.x+p.width/2,p.width);
 return slots.filter(([l,t])=>t-l>=2*r).map(([l,t])=>Math.max(l+r,Math.min(t-r,target)))
  .sort((x,y)=>Math.abs(x-target)-Math.abs(y-target))[0];
}

function elevation(top,x){
 for(let i=1;i<top.length;i++){
  const [a,y]=top[i-1],[b,t]=top[i];
  if(x<=b+eps&&b-a>eps)return between(y,t,(x-a)/(b-a));
 }
}

function edgeType(h,w){
 const roof=w.roof??h.c.roof;
 if(roof==='flat')return 'flat';
 const [x,y]=w.start,dx=(w.end[0]-x)/w.length,dy=(w.end[1]-y)/w.length;
 const planes=w.block?h.blocks.find(b=>b.id===w.block)?.planes:h.planes;
 if(!planes?.length)return;
 const middle=elevation(w.top,w.length/2);
 const normal=planes.filter(([a,b,c])=>Math.abs(a*(x+dx*w.length/2)+b*(y+dy*w.length/2)+c-middle)<eps)
  .map(([a,b])=>b*dx-a*dy);
 if(!normal.length)return;
 if(w.top.every(([,t])=>Math.abs(t-middle)<eps))return Math.min(...normal)>eps?'low':undefined;
 if(normal.every(d=>Math.abs(d)<eps))return 'rake';
}

// Exterior masonry breast and cap are one optional study assembly, not sizing guidance.
function stack(ctx,axis){
 const {h,w,a,b,id,box,add}=ctx;
 const u=freeAxis(h,w,a,b,.42,axis);
 if(u===undefined||Math.abs(u-axis)>eps)return;
 const foot=between(...w.ground,u/w.length),head=elevation(w.top,u)+.72;
 const neck=Math.min(...w.top.map(q=>q[1]))-.55;
 if(id===114){
  const level=x=>between(...w.ground,x/w.length);
  add([[u-.4,level(u-.4)],[u+.4,level(u+.4)],[u+.4,foot+.3],[u-.4,foot+.3]],0,.8);
  box(u-.34,u+.34,foot+.3,neck-.32,0,.76);
  add([[u-.34,neck-.32],[u+.34,neck-.32],[u+.22,neck],[u-.22,neck]],0,.76);
  box(u-.22,u+.22,neck,head,.38,.38);
  box(u-.22,u+.22,neck,neck+.2,0,.38);
 }else{
  box(u-.29,u+.29,head,head+.11,.32,.5);
  for(const x of [u-.18,u+.18])box(x-.035,x+.035,head+.11,head+.29,.39,.36);
  add([[u-.32,head+.29],[u+.32,head+.29],[u+.32,head+.34],[u,head+.42],[u-.32,head+.34]],.3,.54);
 }
}
function gable(ctx){
 const {h,w,a,b,id,s,box,add}=ctx;
 const [x,y]=w.top.reduce((p,q)=>p[1]>q[1]?p:q);
 if(id===130&&(x-.4*s<a||x+.35*s>b))return;
 if(id!==110&&id!==112&&((w.roof??h.c.roof)!=='gable'||x<a+.4||x>b-.4))return;
 if(id===110||id===112||id===113){
  const board=id===112,cap=id===113;
  const start=cap?x-.23*s:a,end=cap?x+.23*s:b;
  for(let i=1;i<w.top.length;i++){
   const l=Math.max(start,w.top[i-1][0]),r=Math.min(end,w.top[i][0]);
   if(r-l<=eps)continue;
   const low=cap ? .06 : board ? -.14*s : -.05*s;
   const high=cap ? .06+.04*s : .06;
   const u=elevation(w.top,l),v=elevation(w.top,r);
   add([[l,u+low],[r,v+low],[r,v+high],[l,u+high]],board?rake:edge,board ? .03 : cap ? rake+.03-edge : rake-edge);
  }
  return;
 }
 if(id===130){
  // Mast foot rests on the original ridge end, behind the cap.
  box(x-.06*s,x+.06*s,y+.07,y+.12,0,edge);
  box(x-.014*s,x+.014*s,y+.12,y+.12+.58*s,.03,.04);
  const t=y+.12+.45*s;
  add([[-.4,0],[-.21,-.105],[-.21,-.02],[.2,-.02],[.35,-.12],[.35,.12],[.2,.02],[-.21,.02],[-.21,.105]]
   .map(([u,v])=>[x+u*s,t+v*s]),.07,.02);
 }else{
  if(h.c.decor?.hearth)return stack(ctx,h.c.decor.hearth.u);
  // Exterior flue on its own plinth, clear of the rake board.
  const u=freeAxis(h,w,a,b,.37,x+.95);
  if(u===undefined)return;
  const t=y+.58,foot=between(...w.ground,u/w.length),d=.16*s;
  if(id===114){
   const l=u-d-.05,r=u+d+.05;
   add([[l,between(...w.ground,l/w.length)],[r,between(...w.ground,r/w.length)],
    [r,foot+.32],[l,foot+.32]],0,.8);
   box(u-d,u+d,foot+.32,t,.39,.39);
   const limit=Math.min(...w.top.map(p=>p[1]))-1;
   for(let v=1;v<limit;v+=1.8)box(u-.09,u+.09,v,v+.07,0,.39);
  }else{
   box(u-.22,u+.22,t,t+.07*s,.38,.42);
   for(const k of [-.14,.14])box(u+k-.02,u+k+.02,t+.07*s,t+.24*s,.44,.28);
   add([[-.25,.24],[.25,.24],[.25,.28],[0,.36],[-.25,.28]].map(([l,v])=>[u+l,t+v*s]),.38,.42);
  }
 }
}

function drainage(ctx){
 const {h,w,a,b,y,id,s,box,add}=ctx;
 const u=freeAxis(h,w,a,b,.18,a+.36),t=y-.15;
 if(id===116){
  // U-channel with end plates and an open throat above the hopper.
  const d=.012*s;
  for(const [l,r] of u===undefined?[[a,b]]:[[a,u-.06],[u+.06,b]])box(l,r,t,t+d,lip,.14);
  for(const z of [lip,.59-d])box(a,b,t+d,y-.035,z,d);
  for(const l of [a,b-d])box(l,l+d,t+d,y-.035,lip+d,.14-2*d);
  return;
 }
 if(u===undefined)return;
 if(id===118){
  const r=.115*s;
  add([[u-.05,t-.15],[u+.05,t-.15],[u+r,t],[u-r,t]],lip,.14);
  box(u-.05,u+.05,t-.25,t-.15,.14,.45);
  return;
 }
 const foot=between(...w.ground,u/w.length)+.2,head=t-.25;
 if(id===117){
  box(u-.05,u+.05,foot+.1,head,.14,.1);
  box(u-.05,u+.05,foot,foot+.1,.14,.22*s);
 }else{
  const count=Math.max(2,Math.ceil((head-foot)/1.7)),d=.025*s;
  for(let i=0;i<count;i++){
   const v=between(foot+.35,head-.22,i/(count-1));
   box(u-.07,u+.07,v-d,v+d,0,.14);
   box(u-.07,u+.07,v-d,v+d,.24,.02);
   for(const l of [u-.07,u+.05])box(l,l+.02,v-d,v+d,.14,.10);
  }
 }
}

function horizontal(ctx){
 const {h,w,a,b,y,id,s,box}=ctx;
 if(id===109)box(a,b,y-.055,y+.055*s,edge,face-edge);
 if(id===111)box(a,b,y-.1*s,y+.075,face,lip-face);
 if(id===121){
  const n=Math.ceil((b-a)/(.18*s)),pitch=(b-a)/n;
  for(let i=0;i<n;i++)box(a+i*pitch,a+(i+1)*pitch-.004,y-.075,y-.055,edge,face-edge);
 }
 if(id===129){
  const n=Math.ceil((b-a)/1.2);
  for(let i=0;i<=n;i++){
   const u=between(a+.1,b-.1,i/n);
   box(u-.02,u+.02,y+.07,y+.07+.22*s,.02,.065);
  }
  for(const t of [.09,.185])box(a+.04,b-.04,y+.07+t*s,y+.07+(t+.028)*s,.085,.03);
 }
 if(id===127){
  const t=y+.07+.38*s;
  box(a,b,y+.07,t,0,.16);
  box(a,b,t,t+.045,0,.19);
 }
 if(id===128){
  const u=freeAxis(h,w,a,b,.14,(a+b)/2),t=y+.07+.78*s;
  if(u===undefined)return;
  box(u-.08,u+.08,y-.28,y-.12,0,.39);
  box(u-.08,u+.08,y-.12,t,.23,.16);
  box(u-.12,u+.12,t,t+.05*s,.21,.2);
 }
 if(id>=116&&id<=119)drainage(ctx);
}

export {buildRoof as build};
function buildRoof(h,w,id,opts={}){
 if(!ids.includes(id)||!h?.c||!w?.top?.length||!w.openings||!h.walls?.includes(w))return [];
 if(!w.start||!w.end||!w.ground||!(w.length>0)||w.top.length<2)return [];
 const s=opts?.scale??1;
 if(!validScale(s))return [];
 const type=edgeType(h,w);
 const required=id===127||id===128?'flat':[110,112,113,114,115,130].includes(id)?'rake':'low';
 if(type!==required)return [];
 const roof=[109,110,113].includes(id);
 const color=[opts?.color,h.colors?.[roof?'roof':'trim'],h.colors?.trim,roof?'#484950':'#72665c'].find(hex);
 const out=[];
 for(const [a,b] of clearRuns(h,w)){
  const parts=[];
  const add=(points,z,depth)=>parts.push({points,z,depth,color});
  const box=(l,r,y,t,z,d)=>add(rect(l,r,y,t),z,d);
  const ctx={h,w,a,b,id,s,add,box,y:w.top[0][1]};
  if(type==='rake')gable(ctx);
  else horizontal(ctx);
  if(parts.every(p=>clear(p,w)))out.push(...parts);
 }
 return out;
}

function clear({points},w){
 const us=points.map(p=>p[0]),ys=points.map(p=>p[1]);
 const l=Math.min(...us),r=Math.max(...us),bottom=Math.min(...ys),top=Math.max(...ys);
 return w.openings.every(o=>o.u+o.width/2<=l||o.u-o.width/2>=r||o.t<=bottom||o.b>=top);
}
