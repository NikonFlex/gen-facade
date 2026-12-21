import {hex,validPaint} from './primitives21.mjs';
// gf#829. Local coordinates in metres. Only additive relief over geometryOnly.
import {defaultDetail,frame} from './details.mjs';
import {basis,screenClear} from './decks.mjs';
import {blocked} from './wings.mjs';

export const ids=Object.freeze([37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58]);
const eps=1e-8;
const paint={trim:'#ede3cd',accent:'#49635a',metal:'#64727b',stone:'#bdb5a4',soil:'#514234'};
const range=n=>Array.from({length:n},(_,i)=>i);
const box=(l,b,r,t)=>[[l,b],[r,b],[r,t],[l,t]];

function kit(h,o,opening,options){
 const {id,scale:s,color,d}=options;
 const parts=[];
 function add(points,z,depth,role='trim'){
  const tone=[color,h.colors?.[role],h.c.colors?.[role],paint[role]].find(hex);
  parts.push({points,z,depth,color:tone,opening});
 }
 const slab=(points,depth,role)=>add(points,0,depth,role);
 const l=o.u-o.width/2,r=l+o.width;
 return {h,o,d,id,s,l,r,b:o.b,t:o.t,parts,add,slab};
}

// Three-sided architrave. A raised outer bead and stepped cap distinguish the wide profile.
function casing({id,s,l,r,b,t,d,slab,add}){
 if(d.parts.some(p=>p.layer==='jamb'||p.layer==='head'))return;
 const wide=id===38,a=(wide ? .15 : .10)*s,z=.04*s;
 for(const x of [l-a,r])slab(box(x,b,x+a,t),z);
 slab(box(l-a,t,r+a,t+a),z);
 if(!wide)return;
 const bead=.032*s;
 for(const x of [l-a,r+a-bead])add(box(x,b,x+bead,t+a-bead),z,.018*s);
 add(box(l-a,t+a-bead,r+a,t+a),z,.018*s);
 slab(box(l-a-bead,t+a,r+a+bead,t+a+bead),.075*s);
}

function crown({id,o,d,s,slab,add}){
 const y=d.outer.t;
 const a=Math.max(o.width/2+.1*s,d.outer.width/2+.025*s);
 const l=o.u-a,r=o.u+a,top=y+(id===41 ? .145 : .10)*s;
 slab(box(l,y,r,top),.095*s);
 if(id===41){
  add(box(l,top-.032*s,r,top),.095*s,.026*s,'stone');
  return;
 }
 const rise=(id===39 ? .15 : .10)*s;
 if(id===39){
  slab([[l,top],[r,top],[o.u,top+rise]],.08*s);
  return;
 }
 // Circular segment through both ends and the specified apex.
 const radius=(a*a+rise*rise)/(2*rise);
 const arc=range(15).map(i=>{
  const x=a*(7-i)/8;
  return [o.u+x,top+rise-radius+Math.sqrt(radius*radius-x*x)];
 });
 slab([[l,top],[r,top],...arc],.08*s);
}

function sill({o,b,id,s,d,slab,add}){
 const base=d.parts.find(p=>p.layer==='sill');
 if(!base)return;
 const lip=({42:.07,43:.08,44:.04})[id]*s;
 const a=Math.max(o.width/2+lip,base.width/2),l=o.u-a,r=o.u+a,z=base.depth;
 if(id===42){
  const low=b-.09*s;
  if(low>=base.y)return;
  slab(box(l,low,r,base.y),z,'stone');
  if(l<base.x-eps)slab(box(l,base.y,base.x,b),z,'stone');
  if(r>base.x+base.width+eps)slab(box(base.x+base.width,base.y,r,b),z,'stone');
  add(box(l,low,r,b),z,.064*s,'stone');
 }else if(id===43){
  // The outward fall is along the extrusion. Quantise to the nearest
  // height, keeping both end levels exact and the error below 6 mm.
  const run=.096*s,fall=.049*s,n=7;
  for(const i of range(n+1)){
   const start=run*Math.max(0,i-.5)/n,end=run*Math.min(n,i+.5)/n;
   add(box(l,b-.1*s,r,b-fall*i/n),z+start,end-start,'metal');
  }
 }else{
  add(box(l,b-.009*s,r,b),z,.055*s,'metal');
  add(box(l,b-.04*s,r,b),z+.055*s,.009*s,'metal');
 }
}

function shutters(k){
 const {id,o,b,t,d,s,slab,add}=k;
 const width=o.width/2,a=.058*s,z=.035*s;
 if(width<3*a||t-b<6*a)return;
 const jamb=d.parts.find(p=>p.layer==='jamb')?.width??0;
 for(const x of [k.l-jamb-width,k.r+jamb]){
  if(id>=47){
   boarded(k,x,width,x<o.u);
   continue;
  }
  const l=x+a,r=x+width-a;
  for(const u of [x,r])slab(box(u,b,u+a,t),z,'accent');
  for(const y of [b,t-a])slab(box(l,y,r,y+a),z,'accent');
  if(id===45){
   const mid=(b+t)/2;
   slab(box(l,mid-a/2,r,mid+a/2),z,'accent');
   for(const [low,high] of [[b+a,mid-a/2],[mid+a/2,t-a]]){
    slab(box(l,low,r,high),z*.5,'accent');
    add(box(l+a/3,low+a/3,r-a/3,high-a/3),z*.5,z*.8,'accent');
   }
  }else{
   const n=Math.ceil((t-b-2*a)/(.08*s)),pitch=(t-b-2*a)/n;
   for(const i of range(n))slab(box(l,b+a+i*pitch,r,b+a+(i+.72)*pitch),z,'accent');
  }
 }
}

function boarded({id,b,t,s,slab,add},x,width,left){
 const n=Math.max(3,Math.round(width/(.115*s))),pitch=width/n,z=.028*s;
 for(const i of range(n))slab(box(x+i*pitch,b,x+(i+1)*pitch-.004*s,t),z,'accent');
 if(id===47)return;
 const a=.065*s,lo=b+.18*(t-b),hi=t-.18*(t-b);
 for(const y of [lo-a,hi])add(box(x,y,x+width,y+a),z,.023*s,'accent');
 const p=left?x+width-a:x,q=left?x:x+width-a;
 add([[p,lo],[p+a,lo],[q+a,hi],[q,hi]],z,.023*s,'accent');
}

// Applied bars on the glass surface. Stop at every existing structural division.
function glazing(k){
 const {id,o,s,h,d,slab}=k;
 if(!d.cells.length||d.cells.length!==o.panes||id===52&&o.panes!==1)return;
 const bar=.024*s,min=h.detail?.minCell??.08;
 for(const {x,y,width:w,height:v} of d.cells){
  if(w<3*min+3*bar||v<4*min+3*bar)return false;
  if(id===52)return fan(k,{x,y,w,v},bar,min);
  const cuts={49:[1/3,2/3],50:[2/3],51:[.25,.75],53:[.72]}[id];
  const rows=cuts.map(f=>y+v*f);
  const columns={49:[.5],50:[1/3,2/3],51:[.25,.75],53:[.5]}[id];
  if(id===51&&w/4-bar/2<min)return false;
  for(const y0 of rows)slab(box(x,y0-bar/2,x+w,y0+bar/2),.022*s);
  for(const [i,top] of [...rows,y+v].entries()){
   if(id===50&&i===0||id===53&&i===1)continue;
   const low=i===0?y:rows[i-1]+bar/2,high=top===y+v?top:top-bar/2;
   for(const f of columns)slab(box(x+w*f-bar/2,low,x+w*f+bar/2,high),.022*s);
  }
 }
}

// A semicircular fanlight inside one rectangular pane. No cutting or moving the opening.
function fan({s,slab},{x,y,w,v},bar,min){
 const r=w/2,u=x+r,base=y+v-r;
 if(r<3*min||base-y<bar+min)return;
 const n=24,z=.022*s;
 const point=(i,radius)=>[u+radius*Math.cos(i*Math.PI/n),base+radius*Math.sin(i*Math.PI/n)];
 slab(box(x,base-bar,x+w,base),z);
 for(const i of range(n)){
  slab([point(i,r-bar),point(i,r),point(i+1,r),point(i+1,r-bar)],z);
 }
 for(const i of [6,12,18]){
  const a=point(i-1,r-bar),b=point(i,r-bar),c=point(i+1,r-bar);
  const f=bar/2/Math.hypot(a[0]-b[0],a[1]-b[1]);
  const inset=p=>p.map((q,j)=>b[j]+f*(q-b[j]));
  const mid=u+bar*(12-i)/5;
  slab([[mid-bar/2,base],[mid+bar/2,base],inset(a),b,inset(c)],z);
 }
}

function planter({d,s,o,add,slab}){
 const y=d.outer.b-.04*s,b=y-.21*s,a=o.width/2+.055*s,l=o.u-a,r=o.u+a;
 const g=.024*s,reach=.29*s;
 slab(box(l,b,r,b+g),reach,'accent');
 for(const x of [l,r-g])slab(box(x,b+g,x+g,y),reach,'accent');
 const inner=box(l+g,b+g,r-g,y);
 slab(inner,g,'accent');
 add(box(l+g,b+g,r-g,y-.035*s),g,reach-2*g,'soil');
 add(inner,reach-g,g,'accent');
 add(box(l,y-.035*s,r,y),reach,.015*s,'accent');
}

function guard({h,d,b,s,o,slab,add}){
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
}

function awning({s,o,d,slab,add}){
 const a=d.outer.width/2+.08*s,l=o.u-a,r=o.u+a,y=d.outer.t;
 // A transverse ridge gives two planar slopes in the wall-local section.
 // Keep the first low edge at least as far out as the old fourth strip.
 const lip=.042*s,front=.714*s,peak=y+.08*s,edge=y-.16*s;
 const frameDepth=Math.max(...d.parts.filter(p=>p.layer!=='sill').map(p=>p.depth));
 const back=Math.max(4*lip,frameDepth+.01);
 if(back>=front-lip-eps)return;
 slab(box(l,y,r,y+.1*s),back,'metal');
 for(const [z,end,t] of [[back,front-lip,.035*s],[front-lip,front,.13*s]]){
  add([[l,edge-t],[o.u,peak-t],[o.u,peak],[l,edge]],z,end-z,'accent');
  add([[o.u,peak-t],[r,edge-t],[r,edge],[o.u,peak]],z,end-z,'accent');
 }
}

function shade({id,s,o,d,b,t,slab,add}){
 const a=d.outer.width/2,l=o.u-a,r=o.u+a,g=.042*s;
 const back=Math.max(...d.parts.filter(p=>p.layer!=='sill').map(p=>p.depth))+.01;
 if(id===57){
  const reach=back+.1*s,n=Math.max(2,Math.ceil((t-b)/(.23*s)));
  for(const x of [l-g,r])slab(box(x,b,x+g,t),reach,'metal');
  for(const i of range(n)){
   const y=b+(t-b)*(i+.5)/n;
   add(box(l,y-.021*s,r,y+.021*s),back,reach-back,'metal');
  }
 }else{
  const top=d.outer.t,z=back+.025*s;
  slab(box(l-g,top,r+g,top+.17*s),.18*s,'metal');
  for(const x of [l-g,r])slab(box(x,b,x+g,top),z+.025*s,'metal');
  const pitch=.047*s,n=Math.floor((top-t+.25*(t-b))/pitch);
  for(const i of range(n)){
   const y=top-i*pitch;
   add(box(l,y-pitch,r,y),z,i===n-1 ? .026*s : (.016+.003*(i%2))*s,'metal');
  }
 }
}

function draw(k){
 const {id}=k;
 if(id<=38)return casing(k);
 if(id<=41)return crown(k);
 if(id<=44)return sill(k);
 if(id<=48)return shutters(k);
 if(id<=53)return glazing(k);
 if(id===54)return planter(k);
 if(id===55)return guard(k);
 if(id===56)return awning(k);
 return shade(k);
}

function bounds(parts){
 const points=parts.flatMap(p=>p.points);
 const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
 const l=Math.min(...xs),r=Math.max(...xs);
 return {l,r,b:Math.min(...ys),t:Math.max(...ys),u:(l+r)/2,width:r-l,
  reach:Math.max(...parts.map(p=>p.z+p.depth))};
}
const overlaps=(a,b)=>a.t>b.b+eps&&b.t>a.b+eps&&Math.abs(a.u-b.u)<(a.width+b.width)/2-eps;
const dot=([x,y],[a,b])=>x*a+y*b;
function separated(points,other,axis){
 const a=points.map(p=>dot(p,axis)),b=other.map(p=>dot(p,axis));
 return Math.max(...a)<=Math.min(...b)+eps||Math.max(...b)<=Math.min(...a)+eps;
}

// Use the actual plan boxes (including rails and covers) in the same basis as scene.mjs.
function obstruction(h,w,p){
 const {axis,normal,point}=basis(w);
 const strip=[point(p.l,0),point(p.r,0),point(p.r,p.reach),point(p.l,p.reach)];
 for(const {center:[x,y,z],size:[a,b,c],angle=0} of h.platforms??[]){
  if(y+b/2<=p.b+eps||y-b/2>=p.t-eps)continue;
  const u=[Math.cos(angle),Math.sin(angle)],v=[u[1],-u[0]];
  const corners=[-a/2,a/2].flatMap(i=>[-c/2,c/2].map(j=>[x+i*u[0]+j*v[0],-z+i*u[1]+j*v[1]]));
  if(![axis,normal,u,v].some(n=>separated(strip,corners,n)))return true;
 }
 for(const wall of h.walls){
  if(wall.index===w.index||(w.join&&wall.block===w.join.id))continue;
  // Reserve the matching projection at a return. Otherwise two awnings can
  // cross mid-air even though neither reaches the opposite wall surface.
  const side=basis(wall),reach=Math.max(frame.projection,p.reach);
  const edge=[wall.start,wall.end,side.point(wall.length,reach),side.point(0,reach)];
  if(![axis,normal,side.axis,side.normal].some(n=>separated(strip,edge,n)))return true;
 }
 return false;
}

function fits(h,w,k,p){
 const floor=Math.floor(k.b/h.c.level)*h.c.level;
 if(p.l<eps||p.r>w.length-eps||p.b<floor-eps||p.t>floor+h.c.level-.07+eps)return false;
 const span=blocked(w,p.b,Math.max(frame.projection,p.reach),.07);
 if(span&&p.r>span[0]+eps&&p.l<span[1]-eps)return false;
 if(h.screens?.length&&!screenClear(h,w,p))return false;
 if(k.id===55&&h.decks?.some(d=>d.base===floor&&[d.wall,d.across].includes(w.index)&&
  Math.abs(p.u-(d.wall===w.index?d.u:d.otherU))<(p.width+d.span)/2))return false;
 return !obstruction(h,w,p);
}

function supportDetail(d,o,parts){
 if(!parts.length)return d;
 const points=parts.flatMap(p=>p.points);
 const t=Math.max(...points.map(p=>p[1])),width=2*Math.max(...points.map(p=>Math.abs(p[0]-o.u)));
 const jamb=parts.find(p=>p.points.some(q=>Math.abs(q[1]-o.b)<eps));
 const xs=jamb?.points.map(p=>p[0])??[0];
 return {...d,outer:{...d.outer,t,width},parts:[...d.parts,{layer:'jamb',depth:Math.max(...parts.map(p=>p.z+p.depth)),width:Math.max(...xs)-Math.min(...xs)}]};
}
export {buildTrim as build};
function buildTrim(h,w,id,opts={}){
 if(!ids.includes(id)||!Array.isArray(w?.openings)||!h?.c||!h.walls||!opts)return [];
 const {scale=1,color=null}=opts;
 if(!validPaint(scale,color))return [];
 const items=w.openings.map((o,i)=>h.metrics?.details?.[w.index]?.items[i]??defaultDetail(o));
 const candidates=[];
 for(const [opening,o] of w.openings.entries()){
  if(o.kind!=='window'||o.shape&&o.shape!=='rect')continue;
  const d=supportDetail(items[opening],o,(opts.support??[]).filter(p=>p.opening===opening)),k=kit(h,o,opening,{id,scale,color,d});
  if(draw(k)===false||!k.parts.length)continue;
  const p=bounds(k.parts);
  if(!fits(h,w,k,p)||items.some((item,i)=>i!==opening&&overlaps(p,item.outer)))continue;
  candidates.push({p,parts:k.parts});
 }
 // Reject both members of a conflict, independent of fixed/keep row order.
 return candidates.flatMap(a=>candidates.some(b=>a!==b&&overlaps(a.p,b.p))?[]:a.parts);
}
