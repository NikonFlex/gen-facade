import {roofGroups} from './roofForms.mjs';
import {exposedRects} from './screens.mjs';
import {groundBounds} from './orientation.mjs';
import {frame} from './details.mjs';
import {basis} from './decks.mjs';
import {requireRule} from './rules.mjs';
import {wallBase} from './wings.mjs';
const eps=1e-8,rad=Math.PI/180;
const valid=(ok,s)=>requireRule(ok,'Тень · '+s);
const {cos,sin}=Math;
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
// NOAA fractional-year approximation. Local standard clock, 365-day year.
export function solar(s,hour){
 const g=2*Math.PI/365*(s.day-1+(hour-12)/24);
 const eq=229.18*(.000075+.001868*cos(g)-.032077*sin(g)-.014615*cos(2*g)-.040849*sin(2*g));
 const decl=.006918-.399912*cos(g)+.070257*sin(g)-.006758*cos(2*g)+.000907*sin(2*g)-.002697*cos(3*g)+.00148*sin(3*g);
 const ha=(15*(hour-s.utc-12)+s.longitude+eq/4)*rad,lat=s.latitude*rad;
 const east=-cos(decl)*sin(ha),north=cos(lat)*sin(decl)-sin(lat)*cos(decl)*cos(ha);
 const up=sin(lat)*sin(decl)+cos(lat)*cos(decl)*cos(ha),a=s.front*rad;
 const azimuth=(Math.atan2(east,north)/rad+360)%360;
 return {hour,azimuth,altitude:Math.asin(Math.max(-1,Math.min(1,up)))/rad,
  dir:[sin(a)*north-cos(a)*east,up,cos(a)*north+sin(a)*east]};
}
function settings(h){
 const s=h.c.sunStudy;
 const keys=['latitude','longitude','utc','day','front','hours','step','wall','deck','part','seat'];
 valid(s&&typeof s==='object'&&Object.keys(s).every(k=>keys.includes(k)),'неизвестные параметры');
 const {latitude,longitude,utc,day,front,hours,step,wall,deck,part,seat}=s;
 valid([latitude,longitude,utc,day,front,step].every(Number.isFinite)&&Math.abs(latitude)<=90&&Math.abs(longitude)<=180&&
  utc>=-12&&utc<=14&&Number.isInteger(day)&&day>=1&&day<=365&&front>=0&&front<360,'координаты, день, пояс или ориентация');
 valid(step>=.04&&step<=.5&&Array.isArray(hours)&&hours.length>0&&hours.length<=24&&
  hours.every((t,i)=>Number.isFinite(t)&&t>=0&&t<24&&(!i||t>hours[i-1])),'часы по возрастанию и шаг 0,04…0,5 м');
 valid(Number.isInteger(wall)&&h.walls[wall],'нет такой стены');
 const d=h.decks[deck];
 valid(Number.isInteger(deck)&&d&&(part==='none'||part==='cover'&&d.cover||part==='balcony'&&d.floor>1),'проверьте элемент площадки');
 if(seat!==undefined){
  valid(seat&&Object.keys(seat).every(k=>['deck','from','to','near','far'].includes(k)),'зона настила');
  const {deck,from,to,near,far}=seat,b=h.decks[deck];
  valid(Number.isInteger(deck)&&b&&[from,to,near,far].every(Number.isFinite)&&from>=0&&from<to&&to<=b.span&&
   near>=0&&near<far&&far<=b.projection,'место за пределами настила');
 }
 return s;
}
// A rising ray may pass over an eave and still enter a slope.
// Clip by all roof half-spaces, then intersect the remaining ray with the plan.
export function blockHit(block,origin,direction,limit=Infinity){
 if(block.interface26){
  const [lower,upper]=block.storeys,base=block.c.level;
  return hitConvexRoof({pts:lower.pts,planes:[[0,0,base]]},origin,direction,limit)||
   hitConvexRoof({pts:upper.pts,planes:block.planes,base},origin,direction,limit);
 }
 if(block.roofForm?.kind!=='cross')return hitConvexRoof(block,origin,direction,limit);
 return roofGroups(block).some(planes=>hitConvexRoof({pts:block.pts,planes},origin,direction,limit));
}
function hitConvexRoof({pts,planes,base},[x,y,z],[dx,dy,dz],limit){
 let lo=eps,hi=limit;
 // The upper volume starts at the slab, leaving open air below a cantilever.
 if(base!==undefined){
  if(Math.abs(dy)<1e-12){if(y<base)return false}
  else if(dy>0)lo=Math.max(lo,(base-y)/dy);
  else hi=Math.min(hi,(base-y)/dy);
 }
 for(const [a,b,c] of planes){
  const k=dy-a*dx+b*dz,q=a*x-b*z+c-y;
  if(Math.abs(k)<1e-12){if(q<0)return false}
  else if(k>0)hi=Math.min(hi,q/k);
  else lo=Math.max(lo,q/k);
  if(hi<=lo)return false;
 }
 const X=x+lo*dx,Z=-z-lo*dz;
 let inside=false;
 for(let i=0;i<pts.length;i++){
  const [u,v]=pts[i],[p,q]=pts[(i+1)%pts.length];
  if((v>Z)!==(q>Z)&&X<u+(p-u)*(Z-v)/(q-v))inside=!inside;
  const det=dx*(q-v)+dz*(p-u);
  if(Math.abs(det)<1e-12)continue;
  const t=((u-x)*(q-v)-(v+z)*(p-u))/det,f=((u-x)*(-dz)-(v+z)*dx)/det;
  if(t>lo&&t<hi&&f>=0&&f<=1)return true;
 }
 return inside;
}
function world(w){
 const {axis:[a,b],point}=basis(w);
 return {yaw:Math.atan2(b,a),normal:[b,0,a],at:(u,y,v)=>{
  const [x,z]=point(u,v);return [x,y,-z];
 }};
}
export function finishBoxes(h,w){
 const {yaw,at}=world(w),boxes=[];
 for(const item of h.metrics.details[w.index].items)for(const p of item.parts){
  const center=at(p.x+p.width/2,p.y+p.height/2,p.depth/2);
  boxes.push({center,size:[p.width,p.height,p.depth],angle:yaw,layer:p.layer});
 }
 for(let i=1;i<w.top.length;i++){
  const [u,y]=w.top[i-1],[v,t]=w.top[i];
  if(v-u<=eps)continue;
  boxes.push({center:at((u+v)/2,(y+t)/2,0),size:[Math.hypot(v-u,t-y),.14,.20],
   angle:yaw,tilt:Math.atan2(t-y,v-u),layer:'eave'});
 }
 return boxes;
}
export function screen(box,dir,limit=Infinity){
 const {center,size,angle=0,tilt=0}=box,a=cos(angle),b=sin(angle),c=cos(tilt),d=sin(tilt);
 const faces=[[a*c,d,-b*c],[-a*d,c,b*d],[b,0,a]].map((axis,i)=>{
  const m=dot(center,axis),r=size[i]/2;
  return {axis,low:m-r,high:m+r,speed:dir&&dot(dir,axis)};
 });
 const top=center[1]+(Math.abs(d)*size[0]+c*size[1])/2;
 return (p,ray=dir)=>{
  if(ray[1]>=0&&p[1]>=top-eps)return false;
  let lo=eps,hi=limit;
  for(const {axis,low,high,speed:cached} of faces){
   const speed=cached??dot(ray,axis);
   const q=dot(p,axis);
   if(Math.abs(speed)<1e-12){if(q<low||q>high)return false;continue}
   const x=(low-q)/speed,y=(high-q)/speed;
   lo=Math.max(lo,Math.min(x,y));hi=Math.min(hi,Math.max(x,y));
   if(hi<=lo)return false;
  }
  return true;
 };
}
export function terrainHit(h,[x,y,z],[dx,dy,dz]){
 const slope=h.c.grade/100,k=dz*slope-dy;
 if(k<=0)return false;
 const t=(y+h.c.base-z*slope)/k,X=x+t*dx,Z=z+t*dz;
 const [left,,right,rear]=groundBounds(h);
 return t>eps&&Z<0&&Z>=-rear&&X>=left&&X<=right;
}
export function siteBoxes(h,includeNeighbours=true){
 const boxes=includeNeighbours?h.metrics.neighbours?.volumes.map(v=>v.box)??[]:[];
 for(const [x,z,u,v,height] of h.c.site?.obstacles??[]){
  boxes.push({center:[(x+u)/2,height/2-h.c.base,(z+v)/2],size:[u-x,height,v-z]});
 }
 if(h.c.site){
  const {gate,gateWidth,depth}=h.c.site;
  for(const sign of [-1,1])boxes.push({center:[gate+sign*(gateWidth/2+.05),.65-h.c.base,depth+.05],size:[.1,1.3,.1]});
 }
 return boxes;
}
function blockers(h,s,dir){
 const blocks=[h,...h.blocks],fixed=[],removed=[];
 for(const b of h.platforms){
  const drop=b.deck===s.deck&&(s.part==='balcony'||s.part==='cover'&&b.part==='cover');
  (drop?removed:fixed).push(screen(b,dir));
 }
 for(const w of h.walls)for(const b of finishBoxes(h,w))fixed.push(screen(b,dir));
 for(const box of siteBoxes(h))fixed.push(screen(box,dir));
 return p=>{
  if(terrainHit(h,p,dir)||blocks.some(b=>blockHit(b,p,dir))||fixed.some(hit=>hit(p)))return 'other';
  return removed.some(hit=>hit(p))?'added':'lit';
 };
}
function grid(cells,step){
 return cells.map(({x,y,width,height})=>{
  const nx=Math.ceil(width/step),ny=Math.ceil(height/step);
  return {x,y,nx,ny,dx:width/nx,dy:height/ny,area:width*height};
 });
}
const sum=(list,f)=>list.reduce((v,p)=>v+f(p),0);
// Spread samples across the width of a strip, instead of always missing thin parallel shadows.
export function phase(i,n){
 const a=.5+(i-(n-1)/2)*.6180339887498949;
 return a-Math.floor(a);
}
function sample(cells,ctx,point,state,draw){
 const area=sum(cells,c=>c.area);
 let added=0,other=0;
 for(const {x,y,nx,ny,dx,dy} of cells){
  if(state!=='sun'){
   if(draw)draw(x,y,nx*dx,ny*dy,state);
   continue;
  }
  for(let i=0;i<nx;i++)for(let j=0;j<ny;j++){
   const u=x+i*dx,v=y+j*dy;
   const k=ctx.classify(point(u+dx*ctx.offset(j,ny),v+dy*ctx.offset(i,nx)));
   if(k==='other')other+=dx*dy;
   if(k==='added')added+=dx*dy;
   if(draw)draw(u,v,dx,dy,k);
  }
 }
 return result(area,other,added,state);
}
function result(area,other,added,state){
 const active=state==='sun'&&area>0;
 const share=a=>active?Math.min(1,a/area):null;
 return {area,state:area?state:'empty',shade:share(other+added),without:share(other),delta:share(added)??0};
}
function byKind(items,kind,state){
 const group=items.filter(o=>o.kind===kind);
 return result(sum(group,x=>x.area),sum(group,x=>x.area*x.without),sum(group,x=>x.area*x.delta),state);
}
function deckSample(h,d,s,ctx,zone){
 const {from=0,to=d.span,near=0,far=d.projection}=zone??{};
 const {at}=world(h.walls[d.wall]);
 // Sample only exposed deck surface, never the interior of a door threshold.
 const door=h.metrics.decks[d.id].door,mid=door.u-d.u+d.span/2;
 const a=Math.max(from,mid-door.width/2),b=Math.min(to,mid+door.width/2);
 const rect=(x,end,y)=>({x,y,width:end-x,height:far-y});
 const regions=near>=frame.edge||a>=b?[rect(from,to,near)]:
  [rect(from,a,near),rect(a,b,frame.edge),rect(b,to,near)];
 const other=h.metrics.decks[d.id].other;
 function trim(r){
  if(!other)return [r];
  const mid=d.span/2+d.otherU-other.door.u;
  const x=Math.max(r.x,mid-other.door.width/2),end=r.x+r.width,b=Math.min(end,mid+other.door.width/2);
  const t=d.projection-frame.edge;
  if(x>=b||far<=t)return [r];
  return [rect(r.x,x,r.y),{x,y:r.y,width:b-x,height:t-r.y},rect(b,end,r.y)];
 }
 const cells=grid(exposedRects(h,d,regions.flatMap(trim).filter(c=>c.width>eps&&c.height>eps)),s.step);
 const value=sample(cells,ctx,(x,v)=>at(d.u-d.span/2+x,d.base+eps,v),ctx.day?'sun':'night');
 if(s.part==='balcony'&&s.deck===d.id){value.without=null;value.delta=null}
 return {deck:d.id,...value};
}
function measure(h,s,hour,draw,offset=phase){
 const w=h.walls[s.wall],{normal,at}=world(w),position=solar(s,hour);
 const {dir}=position,day=dir[1]>eps,incidence=dot(normal,dir);
 const ctx={day,offset,classify:day?blockers(h,s,dir):null};
 const state=!day?'night':incidence<=eps?'back':'sun';
 const items=h.metrics.details[s.wall].items.map((o,index)=>{
  const cells=grid(o.cells,s.step);
  return {index,kind:o.kind,...sample(cells,ctx,(u,y)=>at(u,y,1e-6),state,draw)};
 });
 const decks=h.decks.map(d=>deckSample(h,d,s,ctx));
 const seat=s.seat?deckSample(h,h.decks[s.seat.deck],s,ctx,s.seat):null;
 const target=h.decks[s.deck];
 const detachedExit=s.part==='balcony'&&(target.wall===s.wall||target.across===s.wall)?items.find(it=>{
  const o=w.openings[it.index];
  return o.kind==='exit'&&Math.abs(o.b-target.base)<eps&&Math.abs(o.u-(target.wall===s.wall?target.u:target.otherU))<target.span/2;
 })??null:null;
 return {...position,incidence,items,detachedExit,glass:byKind(items,'window',state),exit:byKind(items,'exit',state),decks,seat};
}
export function shadeStudy(h,offset=phase){
 const s=settings(h);
 return {hours:s.hours.map(hour=>measure(h,s,hour,null,offset))};
}
export function shadeImage(h,index=0){
 const s=h.c.sunStudy,w=h.walls[s.wall],shapes={};
 valid(Number.isInteger(index)&&index>=0&&index<s.hours.length,'нет такого часа');
 const colors={lit:'#fbd36b',other:'#3a6278',added:'#bc5336',back:'#909fa5',night:'#344052'};
 const n=x=>+x.toFixed(5);
 const draw=(x,y,a,b,k)=>{
  shapes[k]??=[];
  shapes[k].push('M'+n(x)+' '+n(-y)+'H'+n(x+a)+'V'+n(-y-b)+'H'+n(x)+'Z');
 };
 measure(h,s,s.hours[index],draw);
 const top=Math.max(...w.top.map(p=>p[1]));
 const points=[...wallBase(w,false),...w.top.slice().reverse()].map(([x,y])=>[x,-y]).join(' ');
 const paths=Object.entries(shapes).map(([k,p])=>'<path data-light="'+k+'" fill="'+colors[k]+'" d="'+p.join('')+'"/>').join('');
 return '<svg xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges" viewBox="0 '+(-top)+' '+w.length+' '+top+'"><polygon fill="#ebe7df" points="'+points+'"/>'+paths+'</svg>';
}
