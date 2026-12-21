import {hex} from './primitives21.mjs';
// Additive details in metres. Only the owning wall emits a through deck.
export const ids=[89,90,91,92,93,94,95,96,97,98,99,100,101,102,103,104,105,107];
const eps=1e-8;
const between=(a,b,n)=>Array.from({length:n+1},(_,i)=>a+(b-a)*i/n);
const overlaps=([a,b],[x,y])=>a<y-eps&&x<b-eps;
const band=(x,r)=>[x-r,x+r];
function door(w,d,u){
 return w.openings.findIndex(o=>o.kind===d.kind&&Math.abs(o.b-d.base)<eps&&
  Math.abs(o.u-u)+o.width/2<=d.span/2-.1+eps);
}
function palette(colors={}){
 const pick=(key,fallback)=>hex(colors?.[key])?colors[key]:fallback;
 return {trim:pick('trim','#eee4ce'),wood:pick('wood','#965f3b'),stone:pick('plinth','#85786c'),
  metal:pick('metal','#394348'),glass:pick('glass','#8ebcc8'),concrete:pick('concrete','#bab7ae')};
}
function drawing(d,opening,override){
 const parts=[];
 function face(points,[z,end],color){
  parts.push({points:points.map(([x,y])=>[x,d.base+y]),z,depth:end-z,color:override??color,opening});
 }
 function box([a,b],[lo,hi],z,color){
  face([[a,lo],[b,lo],[b,hi],[a,hi]],z,color);
 }
 return {parts,face,box};
}
// Both entrances must fit inside the clear strip, including offset fixed doors.
function access(h,w,d,opening){
 const ranges=[band(w.openings[opening].u,w.openings[opening].width/2+.1)];
 if(d.kind==='entry')ranges.push(band(d.u,Math.min(1,d.span/2)));
 if(d.across!==undefined){
  const far=h.walls[d.across],o=far?.openings[door(far,d,d.otherU)];
  if(!o)return null;
  ranges.push(band(d.u+d.otherU-o.u,o.width/2+.1));
 }
 return [Math.min(...ranges.map(r=>r[0])),Math.max(...ranges.map(r=>r[1]))];
}
function context(h,w,d,opts){
 const opening=door(w,d,d.u);
 if(opening<0||h.screens?.some(s=>s.deck===d.id))return null;
 const clear=access(h,w,d,opening);
 if(!clear)return null;
 const [left,right]=band(d.u,d.span/2);
 const through=d.across!==undefined,front=!through&&d.kind!=='entry';
 const inset=.05,far=d.projection-(front?inset:0);
 return {...drawing(d,opening,opts.color),h,w,d,clear,through,front,far,
  l:left+inset,r:right-inset,s:opts.scale??1,c:palette(h.colors)};
}
function room({l,r,clear},width){
 return l+width<=clear[0]+eps&&r-width>=clear[1]-eps;
}
function nearOpening(w,x,vertical){
 return w.openings.some(o=>overlaps(x,band(o.u,o.width/2+.04))&&overlaps(vertical,[o.b,o.t]));
}
function endsClear({h,w,d,l,r,through},width,height){
 const y=[d.base,d.base+height];
 return [[l,l+width],[r-width,r]].every(x=>!nearOpening(w,x,y)&&
  (!through||!nearOpening(h.walls[d.across],[d.otherU+d.u-x[1],d.otherU+d.u-x[0]],y)));
}
function overhead({h,d}){
 if(d.cover)return [d.projection*h.c.coverRatio,h.c.level-.38];
 const upper=h.decks.find(p=>p.wall===d.wall&&p.floor===d.floor+1&&
  Math.abs(p.u-d.u)+d.span/2<=p.span/2+eps);
 return upper&&[Math.min(d.projection,upper.projection),h.c.level-h.r.slab];
}
function columnProfile(id,height,c){
 // Bottom, top, lower and upper half-width, finish. Y dimensions stay tied to the soffit.
 switch(id){
  case 89:return [[0,.12,.17,.17,c.stone],[.12,.2,.145,.12,c.trim],
   [.2,height-.2,.115,.084,c.trim],[height-.2,height-.07,.09,.16,c.trim],
   [height-.07,height,.17,.17,c.trim]];
  case 92:return [[0,.7,.19,.16,c.stone],[.7,.79,.19,.19,c.trim],
   [.79,height-.1,.14,.075,c.wood],[height-.1,height,.14,.14,c.trim]];
  case 93:return [[0,.035,.095,.095,c.metal],[.035,height-.035,.045,.045,c.metal],
   [height-.035,height,.095,.095,c.metal]];
  default:return [[0,.09,.115,.115,c.metal],[.09,height,.095,.095,c.wood]];
 }
}
function columns(ctx,id){
 const {s,c,l,r,far,face}=ctx,roof=overhead(ctx);
 if(!roof)return;
 const [reach,height]=roof,profile=columnProfile(id,height,c);
 const radius=s*Math.max(...profile.flatMap(row=>row.slice(2,4)));
 const z=Math.min(reach,far)-radius;
 if(z-radius<.12||height<2.45||!room(ctx,2*radius))return;
 if(id===91&&height-.46*s<2.1)return;
 if(ctx.through&&!endsClear(ctx,2*radius,height))return;
 for(const [x,sign] of [[l+radius,1],[r-radius,-1]]){
  for(const [a,b,p,q,color] of profile){
   face([[x-p*s,a],[x+p*s,a],[x+q*s,b],[x-q*s,b]],band(z,Math.max(p,q)*s),color);
  }
  if(id===91){
   const u=x+sign*.095*s,t=height;
   const pts=[[u,t-.46*s],[u+sign*.46*s,t],[u+sign*.32*s,t],[u,t-.32*s]];
   face(sign>0?pts:pts.reverse(),band(z,.06*s),c.wood);
  }
 }
}
// A side face can only be extruded along z. Stepped collars keep the same rhythm at returns.
function spindle(ctx,run,mid,id){
 const {s,c}=ctx,{lo,hi,place}=run;
 const shaft=id===94 ? .022*s : .017*s;
 place(band(mid,shaft),[lo,hi],id===105?c.metal:c.trim);
 if(id!==94)return;
 for(const y of [lo+.11,hi-.11]){
  for(const sign of [-1,1]){
   const x=mid+sign*(shaft+.012*s);
   place(band(x,.012*s),band(y,.05),c.trim);
  }
 }
}
function ornament(ctx,run,[a,b],id){
 const {face,c}=ctx,{lo,hi,z}=run,t=.046*ctx.s;
 const m=(a+b)/2,y=(lo+hi)/2;
 if(id===95){
  // Half-depth laps, so the two diagonal members meet without overlapping.
  const k=(z[0]+z[1])/2;
  face([[a,lo],[a+t,lo],[b,hi],[b-t,hi]],[z[0],k],c.wood);
  face([[b-t,lo],[b,lo],[a+t,hi],[a,hi]],[k,z[1]],c.wood);
 }else{
  // Mitred diamond. Flat ends bear on both rails.
  for(const sign of [-1,1]){
   const x=sign<0?a:b;
   const p=m+sign*t,q=x-sign*t;
   const halves=[[[m,lo],[p,lo],[x,y],[q,y]],[[q,y],[x,y],[p,hi],[m,hi]]];
   for(const half of halves)face(sign>0?half:half.reverse(),z,c.metal);
  }
 }
}
function infill(ctx,run,id){
 const {s,c}=ctx,{a,b,lo,hi,place,front}=run;
 if(id===101)return place([a,b],[lo,hi],c.stone);
 const fancy=front&&(id===95||id===105);
 const pitch=({94:.17,95:1,96:.12,97:.85,105:.38,107:.92})[id];
 const step=!front&&[95,105].includes(id) ? .14 : pitch;
 const n=Math.ceil((b-a)/(step*s));
 const grid=between(a,b,n);
 for(let i=0;i<n;i++){
  const x=grid[i],y=grid[i+1];
  if(fancy)ornament(ctx,run,[x,y],id);
  else if(id===97||id===107){
   const jamb=.018*s;
   place([x+jamb,y-jamb],[lo,hi],c.glass);
   for(const edge of [x,y-jamb])place([edge,edge+jamb],[lo,hi],c.metal);
  }else spindle(ctx,run,(x+y)/2,id);
 }
}
function railRuns(ctx,width){
 const {box,l,r,front,far,through,clear}=ctx;
 const faces=front?[[l,r]]:[];
 if(!through&&!front){
  if(clear[0]-l>=.4)faces.push([l,clear[0]]);
  if(r-clear[1]>=.4)faces.push([clear[1],r]);
 }
 const z=[far-width,far];
 const runs=[[l,l+width],[r-width,r]].map(x=>{
  const corner=faces.some(edge=>overlaps(edge,x));
  return {a:0,b:corner?z[0]:far,place:(v,y,color)=>box(x,y,v,color)};
 });
 for(const [a,b] of faces)runs.push({front:true,a,b,z,place:(x,y,color)=>box(x,y,z,color)});
 return runs;
}
function railing(ctx,id){
 const {c,s,h,d,through}=ctx;
 if(id===101&&(d.floor===1||through))return;
 if(id===107&&(!through||!d.cover||h.c.coverRatio!==1))return;
 const height=id===107?h.c.level-.38:h.r.rail;
 const width=(id===101 ? .135 : .065)*s;
 if(!room(ctx,width)||!endsClear(ctx,width,height))return;
 const lo=.075*s,hi=height-lo;
 const trim=[97,105,107].includes(id)?c.metal:id===95?c.wood:c.trim;
 const runs=railRuns(ctx,width);
 if([95,105].includes(id)&&!runs.some(run=>run.front))return;
 for(const run of runs){
  const {a,b,place}=run;
  place([a,b],[0,lo],trim);
  place([a,b],[hi,height],trim);
  infill(ctx,{...run,lo,hi},id);
 }
}
function surface({l,r,far,s,c,box,through,h,w,d},id){
 const [pitch,length,color,thickness]=id===98?[.15,Infinity,c.wood,.022]:
  id===99?[.48,.68,c.stone,.024]:[1.4,1.75,c.concrete,.016];
 // Leave the actual jamb depth clear at both ends of a through deck.
 const clearance=(index,lo,hi)=>Math.max(.04,...(h.metrics?.details?.[index]?.items??[])
  .flatMap(item=>item.parts).filter(p=>overlaps([lo,hi],[p.x,p.x+p.width])&&
   overlaps([d.base,d.base+thickness*s],[p.y,p.y+p.height])).map(p=>p.depth));
 const start=clearance(w.index,l,r);
 const end=far-(through?clearance(d.across,d.u+d.otherU-r,d.u+d.otherU-l):0);
 if(end-start<=.006*s)return;
 const rows=between(start,end,Math.ceil((end-start)/(pitch*s)));
 const cols=between(l,r,Math.max(1,Math.ceil((r-l)/(length*s))));
 const joint=.003*s;
 for(let i=1;i<rows.length;i++){
  for(let j=1;j<cols.length;j++){
   box([cols[j-1]+joint,cols[j]-joint],[0,thickness*s],[rows[i-1]+joint,rows[i]-joint],color);
  }
 }
}
function brackets(ctx){
 const {d,h,w,s,l,r,box,c}=ctx;
 if(d.floor<2||d.across!==undefined||h.blocks.length)return;
 const top=-h.r.slab,drop=.42*s;
 const positions=[l+.22,r-.22].map(x=>band(x,.09*s));
 const y=[d.base+top-drop,d.base+top];
 if(positions.some(x=>nearOpening(w,x,y)))return;
 if(h.decks.some(p=>p.floor===d.floor-1&&
  (p.cover||h.screens.some(screen=>screen.deck===p.id&&screen.height>h.c.level+top-drop))))return;
 for(const x of positions){
  for(let i=0;i<4;i++){
   const reach=d.projection*(.2+.22*i);
   box(x,[top-drop*(4-i)/4,top-drop*(3-i)/4],[0,reach],c.stone);
  }
 }
}
function lattice(ctx,id){
 const {d,h,w,l,r,far,s,c,box}=ctx;
 if(d.cover||ctx.through||d.floor!==1||!room(ctx,.15*s))return;
 if(h.decks.some(p=>p.floor===2&&
  (p.wall!==d.wall||overlaps([l,r],band(p.u,p.span/2)))))return;
 const y=h.c.level-.48,t=.075*s,z=far-t;
 if(y<2.45||nearOpening(w,[l,r],[y,y+3*t]))return;
 for(const x of [[l,l+2*t],[r-2*t,r]])box(x,[0,y],band(z,t),c.wood);
 box([l,r],[y,y+t],band(z,t),c.wood);
 const n=Math.ceil((r-l)/(id===103 ? .5 : .28));
 for(const x of between(l+t/2,r-t/2,n))box(band(x,t/2),[y+t,y+2*t],[0,far],c.wood);
 if(id===104){
  for(const v of between(t,far-t,Math.ceil(far/.3)))
   box([l,r],[y+2*t,y+3*t],band(v,t/3),c.trim);
 }
}
export {buildDeck as build};
function buildDeck(h,w,id,opts={}){
 if(!ids.includes(id)||!Array.isArray(h?.decks)||!w?.openings||!h.c||!h.r)return [];
 const out=[];
 for(const d of h.decks){
  if(d.wall!==w.index)continue;
  const ctx=context(h,w,d,opts??{});
  if(!ctx)continue;
  if(id<=93)columns(ctx,id);
  else if(id>=98&&id<=100)surface(ctx,id);
  else if(id===102)brackets(ctx);
  else if(id===103||id===104)lattice(ctx,id);
  else railing(ctx,id);
  const railingId=[94,95,96,97,101,105,107].includes(id);
  for(const part of ctx.parts){
   if(railingId)part.replacesRail=d.id;
   out.push(part);
  }
 }
 return out;
}
