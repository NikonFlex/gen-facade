import {hex,rect,validPaint} from './primitives21.mjs';
// gf#834. Passive solids only. Local coordinates in metres, as in decks.mjs.
import {basis} from './decks.mjs';
import {blocked} from './wings.mjs';
import {siteBoxes} from './shade.mjs';
import {stairSpec} from './approach.mjs';

export const ids=[133,134,135,136,137,138,139,140,141,142,143];
const eps=1e-8;
const defaults={trim:'#34404b',lens:'#ffe2a6',axis:1.85,offset:.36,gap:.06,eaveHalf:.07};
const range=xs=>[Math.min(...xs),Math.max(...xs)];
const overlaps=(a,b,c,d)=>a<d-eps&&b>c+eps;
function prism(ctx,box,lens=false){
 const [a,b,c,d,z,end]=box;
 const p={points:rect(a,b,c,d),z,depth:end-z,color:lens?ctx.lens:ctx.trim};
 if(lens)p.lens=true;
 if(ctx.opening!==undefined)p.opening=ctx.opening;
 return p;
}
// Conservative projection of rotated 2.0 platforms, screens and site volumes.
function obstacles(h,w){
 const {axis:[a,b]}=basis(w),[x,y]=w.start;
 const local=([u,v])=>[(u-x)*a+(v-y)*b,(u-x)*b-(v-y)*a];
 const boxes=[...h.platforms,...siteBoxes(h)].map(({center,size,angle=0})=>{
  const [u,z]=local([center[0],-center[2]]),t=angle-Math.atan2(b,a);
  const c=Math.abs(Math.cos(t)),s=Math.abs(Math.sin(t));
  const du=(c*size[0]+s*size[2])/2,dz=(s*size[0]+c*size[2])/2;
  return [u-du,u+du,center[1]-size[1]/2,center[1]+size[1]/2,z-dz,z+dz];
 });
 for(const wall of h.walls){
  if(wall.index===w.index)continue;
  const [l,f]=local(wall.start),[r,g]=local(wall.end);
  // Clip diagonal edges to the exterior half-plane before taking their bounds.
  if(Math.max(f,g)<=eps)continue;
  const cross=f===g?l:l+(r-l)*f/(f-g);
  boxes.push([...range([f<0?cross:l,g<0?cross:r]),-Infinity,Math.max(...wall.top.map(p=>p[1])),
   Math.max(0,Math.min(f,g)),Math.max(f,g)]);
 }
 return boxes;
}
function clear(ctx,[a,b,c,d,z,end]){
 return a>=0&&b<=ctx.w.length&&z>=0&&!ctx.boxes.some(([l,r,y,t,f,g])=>
  overlaps(a,b,l,r)&&overlaps(c,d,y,t)&&overlaps(z,end,f,g));
}
// Subtract whole intervals, so even a narrow jamb between two samples splits a strip.
function spans(ctx,[bottom,top,depth]){
 const {w,h,boxes}=ctx,gap=defaults.gap;
 let free=[[w.margins[0],w.length-w.margins[1]]];
 function cut(l,r){
  free=free.flatMap(([a,b])=>[[a,Math.min(l-gap,b)],[Math.max(r+gap,a),b]].filter(([x,y])=>y>x));
 }
 const join=blocked(w,bottom,0,gap);
 if(join)cut(...join);
 for(const box of boxes){
  const [l,r,y,t,f,g]=box;
  if(overlaps(bottom-gap,top+gap,y,t)&&overlaps(0,depth+gap,f,g))cut(l,r);
 }
 const items=h.metrics.details[w.index].items;
 for(const o of [...w.openings,...items.map(i=>i.outer)]){
  if(overlaps(bottom-gap,top+gap,o.b,o.t))cut(o.u-o.width/2,o.u+o.width/2);
 }
 return free.filter(([l,r])=>r>l);
}
function lantern(ctx,part){
 const {s}=ctx;
 const stem=part([-.055,.055,-.11,.11,0,.04]);
 const arm=part([-.026,.026,-.036,.036,.04,.11]);
 const glass=part([-.108,.108,-.14,.14,.11,.31],true);
 const frame=[-1,1].map(k=>part([k*.098-.01,k*.098+.01,-.14,.14,.31,.325]));
 const foot=part([-.125,.125,-.175,-.14,.095,.33]);
 const cap=part([-.145,.145,.14,.235,.085,.34]);
 const [[a,b],[c]]=cap.points;
 cap.points=[[a,b],[c,b],[c-.11*s,b+.095*s],[a+.11*s,b+.095*s]];
 return [stem,arm,foot,glass,...frame,cap,part([-.02,.02,.235,.275,.19,.23])];
}
function cylinder(part){
 // Chords perpendicular to z approximate a vertical cylinder without overlapping prisms.
 const out=[part([-.026,.026,-.075,.075,0,.04])],n=12,r=.075;
 for(let i=0;i<n;i++){
  const half=r*Math.sqrt(1-(2*(i+.5)/n-1)**2);
  const z=.04+i*2*r/n,end=.04+(i+1)*2*r/n;
  for(const [b,t] of [[-.16,-.14],[-.14,.14],[.14,.16]])out.push(part([-half,half,b,t,z,end],b!==-.14));
 }
 return out;
}
function fixture(ctx,x,y){
 const {s,id}=ctx;
 const part=([a,b,c,d,z,end],lens)=>prism(ctx,[x+a*s,x+b*s,y+c*s,y+d*s,z*s,end*s],lens);
 if(id===135)return cylinder(part);
 if(id===134)return [part([-.09,.09,-.17,.17,0,.065]),part([-.068,.068,-.139,.139,.065,.097],true)];
 return lantern(ctx,part);
}
// spans() returns disjoint ordered intervals cut by the door itself.
// Compare their boundaries outwards from the door, preferring free space
// at the first difference. Identical profiles retain the original left tie.
function preferRight(free,u){
 const left=free.filter(([,r])=>r<=u).flat().reverse().map(x=>u-x);
 const right=free.filter(([l])=>l>=u).flat().map(x=>x-u);
 for(let i=0;i<Math.min(left.length,right.length);i++){
  const delta=right[i]-left[i];
  if(Math.abs(delta)>eps)return i%2===0?delta<0:delta>0;
 }
 return right.length>left.length;
}
// A pin selects among feasible placements only. Rebuild the prisms locally,
// including the original arithmetic for old pins. decor21 still checks the
// entire snapshot (wall, opening, colours, depth and all vertices).
function pinnedLantern(ctx,centres,y,place){
 const lock=ctx.h.c.decor?.locks?.find(l=>l.id===ctx.id);
 if(!lock)return;
 let saved;
 try{saved=JSON.parse(lock.snapshot)}catch{return []}
 for(const x of centres)for(const parts of [place(x),fixture(ctx,x,y)]){
  if(parts.every((p,i)=>JSON.stringify(p.points)===JSON.stringify(saved?.[i]?.[2]?.points)))return parts;
 }
 return [];
}
function entrance(ctx,o){
 const {id,w}=ctx,y=o.b+defaults.axis;
 const model=fixture(ctx,0,y),points=model.flatMap(p=>p.points);
 const [left,right]=range(points.map(p=>p[0])),[bottom,top]=range(points.map(p=>p[1]));
 if(top>Math.min(o.t,ctx.h.c.level,...w.top.map(p=>p[1]))-defaults.gap)return [];
 const free=spans(ctx,[bottom,top,Math.max(...model.map(p=>p.z+p.depth))]);
 const offset=o.width/2+defaults.offset;
 const centres=[-1,1].map(k=>o.u+k*offset)
  .filter(x=>free.some(([l,r])=>x+left>=l&&x+right<=r));
 if(id===136&&centres.length!==2)return [];
 if(id===133&&centres.length){
  // Use one local model and the same arithmetic from the opposite wall
  // ends. Independent sums can straddle a half-millimetre rounding tie.
  function place(x){
   const rightSide=x>o.u,origin=(rightSide?o.u:w.length-o.u)+offset;
   const project=dx=>rightSide?origin+dx:w.length-(origin-dx);
   return model.map(p=>({...p,points:p.points.map(([dx,y])=>[project(dx),y])}));
  }
  const pinned=pinnedLantern(ctx,centres,y,place);
  return pinned??place(centres.length===2&&preferRight(free,o.u)?centres[1]:centres[0]);
 }
 return centres.slice(0,id===136?2:1).flatMap(x=>fixture(ctx,x,y));
}
function pendant(ctx,o){
 const {h,w,s}=ctx;
 const cover=h.platforms.find(p=>p.part==='cover'&&p.wall===w.index&&h.decks[p.deck].kind==='entry');
 if(!cover)return [];
 const [x,y,z]=cover.local,top=y-cover.size[1]/2,bottom=top-.26*s;
 if(bottom<Math.max(2.15,o.t+.05)||z<.16*s||Math.abs(x-o.u)+.15*s>cover.size[0]/2)return [];
 if(!clear(ctx,[o.u-.15*s,o.u+.15*s,bottom,top,z-.15*s,z+.15*s]))return [];
 const part=(r,a,b,lens)=>prism(ctx,[o.u-r*s,o.u+r*s,top-b*s,top-a*s,z-r*s,z+r*s],lens);
 return [part(.075,0,.03),part(.012,.03,.10),part(.15,.10,.14),part(.11,.14,.26,true)];
}
function spots(ctx){
 const {w,s}=ctx,out=[];
 for(let i=1;i<w.top.length;i++){
  const [a,y]=w.top[i-1],[b,t]=w.top[i];
  if(Math.abs(y-t)>eps)continue;
  const top=y-defaults.eaveHalf,base=top-.045*s;
  for(const [l,r] of spans(ctx,[base,top,.09])){
   const start=Math.max(a,l),width=Math.min(b,r)-start;
   if(width<.24*s)continue;
   const n=Math.ceil(width/(2.4*s));
   for(let j=0;j<n;j++){
    const x=start+width*(j+.5)/n;
    out.push(prism(ctx,[x-.06*s,x+.06*s,base+.012*s,top,.008,.088]),
     prism(ctx,[x-.045*s,x+.045*s,base,base+.012*s,.016,.08],true));
   }
  }
 }
 return out;
}
function steps(ctx){
 const {h,s}=ctx,{width,risers,rise}=stairSpec(h),out=[];
 if(risers<2||rise<.07*s)return [];
 const stairs=h.platforms.filter(p=>p.deck===0&&p.role==='plinth'&&p.size[0]===width);
 if(stairs.length!==risers-1)return [];
 for(const {center:[u,y,z],size:[,height,d]} of stairs){
  const level=y+height/2-rise/2,face=z+d/2;
  for(const side of [-1,1]){
   const at=u+side*(width/2-.2);
   const part=(r,k,a,b)=>[at-r*s,at+r*s,level-k*s,level+k*s,face+a*s,face+b*s];
   if(!clear(ctx,part(.09,.03,0,.024)))return [];
   out.push(prism(ctx,part(.09,.03,0,.014)),prism(ctx,part(.069,.016,.014,.024),true));
  }
 }
 return out;
}
function bollard(ctx,x,z,y){
 const {s}=ctx;
 const part=(r,a,b)=>[x-r*s,x+r*s,y+a*s,y+b*s,z-r*s,z+r*s];
 if(!clear(ctx,part(.1,0,.65)))return [];
 return [prism(ctx,part(.1,0,.04)),prism(ctx,part(.047,.04,.48)),
  prism(ctx,part(.073,.48,.62),true),prism(ctx,part(.086,.62,.65))];
}
function terrace(ctx){
 const {h,w,s}=ctx,out=[];
 for(const d of h.decks){
  if(d.wall!==w.index||d.floor!==1||d.across!==undefined||d.original&&!h.terrace)continue;
  for(const sign of [-1,1]){
   const x=d.u+sign*(d.span/2-.24*s);
   if(w.openings.some(o=>o.kind!=='window'&&o.b<.65*s&&Math.abs(o.u-x)<o.width/2+.18*s))continue;
   if(d.original&&Math.abs(x-d.u)<stairSpec(h).width/2+.18*s)continue;
   out.push(...bollard(ctx,x,d.projection-.24*s,d.base));
  }
 }
 return out;
}
function pavingBand(poly,low,high){
 const xs=[];
 for(let i=0;i<poly.length;i++){
  const [x,z]=poly[i],[u,v]=poly[(i+1)%poly.length];
  if(z>=low&&z<=high)xs.push(x);
  for(const at of [low,high]){
   if((z-at)*(v-at)<0)xs.push(x+(u-x)*(at-z)/(v-z));
  }
 }
 return xs;
}
function path(ctx){
 const {h,s}=ctx,route=h.metrics.approach;
 if(!route)return [];
 const {site,paving,stairs}=route,out=[];
 const length=site.depth-stairs.foot;
 for(const fraction of [.25,.75]){
  if(length<1)break;
  const z=stairs.foot+fraction*length;
  // Bound the paving across the entire foot of the post, including diagonal bends.
  const [l,r]=range(paving.flatMap(poly=>pavingBand(poly,z-.15*s,z+.15*s)));
  for(const x of [l-.24*s,r+.24*s]){
   if(x>=.15*s&&x<=ctx.w.length-.15*s)out.push(...bollard(ctx,x,z,-h.c.base));
  }
 }
 return out;
}
function strips(ctx){
 const {w,h,s,id}=ctx,out=[];
 const plinth=id===143,y=plinth?-.09:h.c.level-.22;
 const b=y-.02*s,t=y+.02*s;
 if(plinth&&Math.max(...w.ground)>b-defaults.gap)return [];
 if(t>Math.min(...w.top.map(p=>p[1]))-.12)return [];
 for(const [l,r] of spans(ctx,[b,t,.035*s])){
  if(r-l<.4*s)continue;
  out.push(prism(ctx,[l,r,b,t,0,.02*s]),
   prism(ctx,[l+.02*s,r-.02*s,y-.011*s,y+.011*s,.02*s,.035*s],true));
 }
 return out;
}
export {buildLight as build};
function buildLight(h,w,id,opts={}){
 if(!ids.includes(id)||!w||h?.walls?.[w.index]!==w||!Array.isArray(w.openings)||!opts)return [];
 if(!h.c||!h.r||!Array.isArray(h.platforms)||!Array.isArray(h.decks)||!h.metrics?.details?.[w.index]?.items)return [];
 if(!(w.length>0)||![w.start,w.end,w.top,w.margins,w.ground].every(v=>Array.isArray(v)&&v.length>=2))return [];
 const {scale:s=1,color=null}=opts;
 if(!validPaint(s,color))return [];
 const trim=color??(hex(h.colors?.trim)?h.colors.trim:defaults.trim);
 const ctx={h,w,id,s,trim,lens:defaults.lens,boxes:obstacles(h,w)};
 if(id<=137||id===139||id===141){
  const opening=w.openings.findIndex(o=>o.kind==='entry');
  if(opening<0||w.index!==0)return [];
  if(id===141)return path(ctx);
  ctx.opening=opening;
  if(id===139)return steps(ctx);
  return id===137?pendant(ctx,w.openings[opening]):entrance(ctx,w.openings[opening]);
 }
 if(id===138)return spots(ctx);
 if(id===140)return terrace(ctx);
 return strips(ctx);
}
