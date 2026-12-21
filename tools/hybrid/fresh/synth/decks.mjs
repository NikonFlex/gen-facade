import {prepareScreens,checkPassage} from './screens.mjs';
import {requireRule as check} from './rules.mjs';
import {signedArea} from './wings.mjs';

const eps=1e-8;
const dot=([a,b],[x,y])=>a*x+b*y;
const ground=(c,[,z])=>-c.base-Math.max(z,0)*c.grade/100;
export function basis(w){
 const [x,z]=w.start,a=(w.end[0]-x)/w.length,b=(w.end[1]-z)/w.length;
 return {axis:[a,b],normal:[b,-a],point:(u,v)=>[x+a*u+b*v,z+b*u-a*v]};
}
export function footprint(w,u,span,depth){
 const {axis,normal,point}=basis(w),a=u-span/2,b=u+span/2;
 return {axis,normal,pts:[point(a,0),point(b,0),point(b,depth),point(a,depth)]};
}
function overlaps(a,b,gap=0){
 return [a.axis,a.normal,b.axis,b.normal].every(axis=>{
  const x=a.pts.map(p=>dot(p,axis)),y=b.pts.map(p=>dot(p,axis));
  return Math.max(...x)+gap>Math.min(...y)+eps&&Math.max(...y)+gap>Math.min(...x)+eps;
 });
}
function touchesEdge(d,a,b){
 const axes=[d.axis,d.normal,[a[1]-b[1],b[0]-a[0]]];
 return axes.every(n=>{
  const values=d.pts.map(p=>dot(p,n)),x=dot(a,n),y=dot(b,n);
  return Math.max(...values)>=Math.min(x,y)-eps&&Math.max(x,y)>=Math.min(...values)-eps;
 });
}
function validate(h,d){
 const {c}=h,w=h.walls[d.wall];
 check(Number.isInteger(d.wall)&&w,'Нет стены площадки');
 check(Number.isInteger(d.floor)&&d.floor>=1&&d.floor<=(w.floors??c.floors),'Нет этажа площадки');
 check(typeof d.cover==='boolean','Проверьте навес');
 check(Number.isFinite(d.u)&&Number.isFinite(d.span)&&d.span>=2&&d.span<=8&&
  d.u-d.span/2>=.4-eps&&d.u+d.span/2<=w.length-.4+eps,'Площадка выходит за границы стены');
 check(Number.isFinite(d.projection)&&d.projection>=1&&(d.across!==undefined||d.projection<=4),'Недопустимый вылет площадки');
}
export function facing(d,index,ratio=1,depth=0){
 return d.across===index?{...d,wall:index,u:d.otherU,cover:d.cover&&(1-ratio)*d.projection<=depth+eps}:d;
}
function bridge(h,d){
 const a=h.walls[d.wall],b=h.walls[d.across];
 check(Number.isInteger(d.wall)&&Number.isInteger(d.across)&&a&&b&&!('projection' in d),'Веранда требует пару стен без заданного вылета');
 const {point,normal}=basis(a),opposite=basis(b);
 check(Math.hypot(normal[0]+opposite.normal[0],normal[1]+opposite.normal[1])<eps,'Стены веранды не встречные');
 const p=point(d.u,0);
 d.projection=dot(b.start,normal)-dot(p,normal);
 d.otherU=dot(p,opposite.axis)-dot(b.start,opposite.axis);
 check(d.projection>=h.r.clearance,'Малый пролёт веранды');
 validate(h,facing(d,b.index));
}
function validateLoggia(h,w,d){
 check(d.loggia===true&&d.floor===2&&!w.block&&d.across===undefined&&d.cover&&h.c.coverRatio===1,
  'Лоджия требует второго этажа и полного покрытия без перехода');
 const n=h.pts.length;
 const flanks=[h.pts[(w.index+n-1)%n],h.pts[(w.index+2)%n]];
 for(const [i,p] of flanks.entries()){
  const end=i?w.end:w.start;
  const edge=[p[0]-end[0],p[1]-end[1]];
  check(Math.abs(dot(edge,d.axis))<eps&&dot(edge,d.normal)>=d.projection-eps,
   'Лоджия выходит из прямоугольного углубления фасада');
 }
}
function place(h,input,kind,original){
 const {c,r}=h;
 const d={...input,kind,original,id:h.decks.length};
 if(d.across!==undefined)bridge(h,d);
 validate(h,d);
 const w=h.walls[d.wall];
 d.base=(d.floor-1)*c.level;
 Object.assign(d,footprint(w,d.u,d.span,d.projection));
 if(d.loggia!==undefined&&d.loggia!==false)validateLoggia(h,w,d);
 d.ground=d.pts.map(p=>ground(c,p));
 check(Math.max(...d.ground)<d.base-r.slab-eps,'Площадка пересекает склон');
 if(!original){
  if(w.block)check(d.pts.every(p=>p[1]>=-eps),'Площадка крыла выходит перед входной стеной');
  // Only cantilevered balconies can pass above a complete lower roof.
  const below=new Set(h.blocks.filter(b=>d.floor>1&&d.across===undefined&&
   b.floors*c.level+b.rise+r.roofGap<=d.base-r.slab+eps).map(b=>b.id));
  for(const other of h.walls){
   if(w===other||other.index===d.across||below.has(other.block))continue;
   check(!touchesEdge(d,other.start,other.end),'Площадка касается стены или крыла');
  }
  for(const b of h.blocks)if(!below.has(b.id)&&b.id!==w.block&&b.id!==h.walls[d.across]?.block)check(!overlaps(d,{...b,normal:[b.axis[1],-b.axis[0]]},.05),'Площадка пересекает крыло');
 }
 for(const p of h.decks){
  if(!overlaps(d,p,.10))continue;
  check(d.floor!==p.floor,'Площадки пересекаются на этаже');
  const [low,high]=d.floor>p.floor?[p,d]:[d,p];
  if(high.floor-low.floor===1&&low.cover){
   const roof=footprint(h.walls[low.wall],low.u,low.span,low.projection*c.coverRatio);
   check(!overlaps(roof,high,.10),'Навес под верхней площадкой');
  }
 }
 h.decks.push(d);
}
export function prepareDecks(h){
 const {c}=h,u=c.width*c.entryAt;
 check(Array.isArray(c.decks)&&c.decks.length<=64&&typeof c.canopy==='boolean','Проверьте площадки');
 check(!c.decks.length||c.composition!=='legacy'||c.fixed!==null,'Для новых площадок нужна свободная раскладка');
 h.decks=[];
 place(h,{wall:0,floor:1,u,span:h.landing,projection:h.terrace?c.projection:1,cover:c.canopy},'entry',true);
 if(h.balcony)place(h,{wall:0,floor:2,u,span:c.span,projection:c.projection,cover:false},'exit',true);
 for(const d of c.decks){
  check(d&&Object.keys(d).every(k=>['wall','floor','u','span','projection','cover','across','loggia'].includes(k)),'Параметры площадки');
  place(h,{cover:false,...d},'exit',false);
 }
 const e=h.extent;
 for(const d of h.decks)for(const [x,z] of d.pts){
  e.left=Math.min(e.left,x);e.right=Math.max(e.right,x);e.depth=Math.max(e.depth,z);
 }
 e.width=e.right-e.left;
 prepareScreens(h,basis);
}
export function doorsOn(h,w,floor){
 return h.decks.map(d=>facing(d,w.index,h.c.coverRatio)).filter(d=>d.wall===w.index&&d.floor===floor).sort((a,b)=>a.u-b.u);
}
export function railEnds(d){
 return d.original&&d.floor===1?[]:[d.u-d.span/2,d.u+d.span/2];
}
function obstruction(h,d,sill){
 if(sill<h.r.rail+.04)return d;
 if(!d.cover||sill>=h.c.level-.22)return null;
 return footprint(h.walls[d.wall],d.u,d.span,d.projection*h.c.coverRatio);
}
// Project the part of each neighbouring deck inside the outward opening strip.
function neighbourCuts(h,w,floor,sill){
 const {axis,normal}=basis(w),cuts=[];
 for(const d of h.decks){
  if(d.original||d.wall===w.index||d.across===w.index||d.floor!==floor)continue;
  const shape=obstruction(h,d,sill);
  if(!shape)continue;
  append(shape,.05+h.detail.side);
 }
 for(const s of h.screens)if(s.floor===floor&&sill<s.height+.06)append(s,.06+Math.max(.04,h.detail.side));
 function append(shape,margin){
  const pts=shape.pts.map(p=>[dot(p,axis)-dot(w.start,axis),dot(p,normal)-dot(w.start,normal)]);
  const xs=[],lo=-.05,hi=h.r.clearance+.05;
  for(let i=0;i<pts.length;i++){
   const [x,y]=pts[i],[u,v]=pts[(i+1)%pts.length];
   if(y>=lo&&y<=hi)xs.push(x);
   for(const k of [lo,hi])if((y-k)*(v-k)<0)xs.push(x+(u-x)*(k-y)/(v-y));
  }
  if(xs.length)cuts.push([Math.min(...xs)-margin,Math.max(...xs)+margin]);
 }
 return cuts;
}
export function splitAtDoors(h,w,floor,left,right,sill){
 const ranges=[],obstacles=neighbourCuts(h,w,floor,sill);
 for(const d of doorsOn(h,w,floor)){
  const gap=d.kind==='entry'?Math.max(h.r.pier,h.c.entryGap):h.r.pier;
  obstacles.push([d.u-h.r.door/2-gap,d.u+h.r.door/2+gap]);
  if(sill<h.r.rail+.10)for(const x of railEnds(d))obstacles.push([x-h.r.pier/2,x+h.r.pier/2]);
 }
 for(const [a,b] of obstacles.sort((u,v)=>u[0]-v[0])){
  if(b<=left||a>=right)continue;
  if(left<a)ranges.push([left,a]);
  left=Math.max(left,b);
 }
 if(left<right)ranges.push([left,right]);
 return ranges;
}
const matches=(d,o)=>o.kind===d.kind&&Math.abs(o.b-d.base)<eps&&Math.abs(o.u-d.u)+o.width/2<=d.span/2-.1+eps;
export function deckObstructs(h,w,o,d,gap){
 if(d.original||o.t<=d.base-h.r.slab)return false;
 const shape=obstruction(h,d,o.b-d.base);
 return !!shape&&overlaps(shape,footprint(w,o.u,o.width,h.r.clearance),gap);
}
export function screenClear(h,w,o){
 if(!h.screens.length)return true;
 const strip=footprint(w,o.u,o.width,h.r.clearance);
 return !h.screens.some(s=>o.t>s.base&&o.b<s.base+s.height&&overlaps(s,strip,.04));
}
export function validateAccess(h,w){
 const sides=h.decks.map(d=>facing(d,w.index,h.c.coverRatio));
 const places=sides.filter(d=>d.wall===w.index);
 for(const o of w.openings){
  check(screenClear(h,w,o),'Экран в зазоре проёма');
  if(o.kind!=='window'){
   for(const d of places)if(matches(d,o))checkPassage(h,d,o);
  }
  if(o.kind!=='window')check(o.t-o.b>=2&&places.filter(d=>matches(d,o)).length===1,'Нет площадки или неверная роль двери');
  for(const d of sides){
   if(d.wall===w.index){
    if(o.t>d.base&&o.b<d.base+h.r.rail+.10)for(const x of railEnds(d)){
     check(Math.abs(x-o.u)>=o.width/2+.1-eps,'Ограждение пересекает проём');
    }
    if(d.cover&&Math.abs(d.u-o.u)<(d.span+o.width)/2&&o.b<d.base+h.c.level-.22&&o.t>d.base+h.c.level-.38)
     check(false,'Навес пересекает проём');
    continue;
   }
   check(!deckObstructs(h,w,o,d,.04),'Площадка перекрывает зазор перед соседним проёмом');
  }
 }
 for(const d of places)check(w.openings.filter(o=>matches(d,o)).length===1,'Площадке нужен один выход или вход');
}
function halfspace(pts,n,limit){
 const out=[];
 for(let i=0;i<pts.length;i++){
  const p=pts[i],q=pts[(i+1)%pts.length],a=dot(p,n)-limit,b=dot(q,n)-limit;
  if(a<=0)out.push(p);
  if(a*b<0)out.push(p.map((x,j)=>x+(q[j]-x)*a/(a-b)));
 }
 return out;
}
function intersection(pts,d){
 for(const axis of [d.axis,d.normal])for(const sign of [-1,1]){
  const n=axis.map(x=>sign*x);
  pts=halfspace(pts,n,Math.max(...d.pts.map(p=>dot(p,n))));
 }
 return pts;
}
const polygonArea=pts=>Math.abs(signedArea(pts));
// Disjoint within a level. Partition the union by inclusion/exclusion across levels.
function overhead(h,d){
 const upper=h.decks.filter(p=>p.floor>d.floor&&overlaps(p,d));
 if(d.cover)upper.unshift({...footprint(h.walls[d.wall],d.u,d.span,d.projection*h.c.coverRatio),floor:d.floor});
 return Math.max(0,Math.min(d.span*d.projection,unionArea(d.pts,upper)));
}
export function unionArea(outline,upper){
 function union(pts,start,floor){
  let area=0;
  for(let i=start;i<upper.length;i++){
   const p=upper[i];
   if(p.floor===floor)continue;
   const overlap=intersection(pts,p);
   if(overlap.length>=3)area+=polygonArea(overlap)-union(overlap,i+1,p.floor);
  }
  return area;
 }
 return union(outline,0,-1);
}
function endpoint(h,d){
 const {wall,floor}=d;
 const o=h.walls[wall].openings.find(o=>matches(d,o));
 const z=h.c.rooms.find(z=>z.wall===wall&&z.floor===floor&&o.u-o.width/2>=z.from-eps&&o.u+o.width/2<=z.to+eps);
 return {wall,room:z?.id??null,use:z?.use??null,door:{kind:o.kind,u:o.u,width:o.width},threshold:o.b-d.base};
}
export function deckMetrics(h){
 return h.decks.map(d=>{
  const {id,wall,floor,span,projection,base,normal,cover}=d;
  const area=span*projection;
  return {id,wall,floor,span,projection,normal,area,cover,coverDepth:cover?projection*h.c.coverRatio:0,coveredArea:overhead(h,d),
   type:d.across!==undefined?'veranda':floor>1?'balcony':id===0&&!h.terrace?'porch':'terrace',
   ...(d.loggia?{loggia:true}:{}),...endpoint(h,d),...(d.across!==undefined?{other:endpoint(h,facing(d,d.across))}:{}),drop:d.ground.map(y=>base-y)};
 });
}
function appendBoxes(h,d,out){
 const w=h.walls[d.wall],{point,axis}=basis(w),{r}=h;
 const {u,span,projection:depth,base:y}=d;
 const angle=Math.atan2(axis[1],axis[0]);
 function add(part,role,x,height,v,size){
  const [a,b]=point(x,v);
  out.push({deck:d.id,wall:d.wall,part,role,center:[a,height,-b],angle,size,local:[x,height,v]});
 }
 const reach=h.metrics.decks[d.id].coverDepth;
 if(d.cover)add('cover','roof',u,y+h.c.level-.3,reach/2,[span,.16,reach]);
 if(d.original)return;
 add('slab','accent',u,y-r.slab/2,depth/2,[span,r.slab,depth]);
 if(d.floor===1)for(const s of [-1,1])for(const v of [.12,depth-.12]){
  const x=u+s*(span/2-.12),g=ground(h.c,point(x,v));
  add('support','plinth',x,(g-r.slab)/2,v,[.16,-g-r.slab,.16]);
  out.at(-1).feet=[-.08,.08].flatMap(a=>[-.08,.08].map(b=>{
   const pt=point(x+a,v+b);
   return [pt[0],ground(h.c,pt),-pt[1]];
  }));
 }
 const post=(x,v)=>add('post','trim',x,y+r.rail/2,v,[.042,r.rail,.042]);
 const count=Math.ceil(span/.2),side=Math.ceil(depth/.2);
 if(d.across===undefined){
  add('rail','trim',u,y+r.rail,depth,[span,.07,.07]);
  for(let i=0;i<=count;i++)post(u+span*(i/count-.5),depth);
 }
 for(const sign of [-1,1]){
  const x=u+sign*span/2;
  add('rail','trim',x,y+r.rail,depth/2,[.07,.07,depth]);
  for(let i=0;i<side;i++)post(x,depth*(i+.5)/side);
 }
}
export function otherPlatforms(h){
 const out=[];
 for(const d of h.decks)appendBoxes(h,d,out);
 return out.sort((a,b)=>(a.local[2]+a.size[2]/2)-(b.local[2]+b.size[2]/2));
}
