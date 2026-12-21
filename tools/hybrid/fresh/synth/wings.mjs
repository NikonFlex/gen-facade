import {requireRule as check} from './rules.mjs';
const eps=1e-8;
const options=['wall','from','to','depth','floors','roof','rise'];
const dot=([a,b],[x,y])=>a*x+b*y;
const direction=({start:[x,y],end:[a,b],length:L})=>[(a-x)/L,(b-y)/L];
export function signedArea(pts){
 return pts.reduce((s,[x,y],i)=>{
  const [a,b]=pts[(i+1)%pts.length];
  return s+x*b-y*a;
 },0)/2;
}
function validate(h,z){
 check(z&&options.every(k=>Object.hasOwn(z,k))&&Object.keys(z).every(k=>options.includes(k)),'Проверьте параметры крыла');
 check(Number.isInteger(z.wall)&&z.wall>0&&z.wall<h.pts.length,'Нужна боковая или задняя стена основного дома');
 const w=h.walls[z.wall],{from,to,depth,floors,rise,roof}=z;
 check(!w.join,'Только одно крыло на одной стене');
 check([from,to,depth,rise].every(Number.isFinite)&&from>=.5&&to<=w.length-.5&&to-from>=1.5&&depth>=1.5&&depth<=12,'Границы примыкания или глубина крыла');
 check(Number.isInteger(floors)&&floors>=1&&floors<h.c.floors,'Крыло должно быть ниже основного дома');
 check(['flat','shed','hip','gable'].includes(roof)&&(roof==='flat'?rise===0:rise>=.2&&rise<=h.c.level-.3),'Проверьте кровлю крыла');
 return w;
}
function footprint(h,w,z){
 const [x,y]=direction(w),n=[-y,x];
 const boundary=dot(n,w.start);
 check(h.pts.every(p=>dot(p,n)>=boundary-eps),'Крыло требует внешней опорной грани');
 const at=(u,v)=>[w.start[0]+x*u+y*v,w.start[1]+y*u-x*v];
 const a=at(z.from,0),b=at(z.to,0),c=at(z.from,z.depth),d=at(z.to,z.depth);
 const pts=[a,c,d,b];
 check(pts.every(p=>p[1]>=-eps),'Крыло выходит перед входной стеной');
 check(pts.every(p=>h.c.base+h.c.grade*p[1]/100>=.12-eps),'Земля выше цоколя крыла');
 for(const other of h.blocks){
  const axes=[n,[x,y],other.axis,[-other.axis[1],other.axis[0]]];
  check(axes.some(axis=>{
   const u=pts.map(p=>dot(p,axis)),v=other.pts.map(p=>dot(p,axis));
   return Math.max(...u)<Math.min(...v)-eps||Math.max(...v)<Math.min(...u)-eps;
  }),'Крылья пересекаются');
 }
 return pts;
}
function planesFor(z,axis,origin,eaves,roofPlanes){
 const width=z.to-z.from,d=z.depth;
 const local=roofPlanes([[0,0],[width,0],[width,d],[0,d]],{...z,width,ridgeAt:.5},eaves);
 const [x,y]=axis;
 return local.map(([a,b,c])=>{
  const normal=[a*x-b*y,a*y+b*x];
  return [...normal,c-dot(normal,origin)];
 });
}
function appendWing(h,z,api){
 const host=validate(h,z),pts=footprint(h,host,z),axis=direction(host);
 const id=h.blocks.length+1,planes=planesFor(z,axis,pts[1],h.c.level*z.floors,api.roofPlanes);
 const section=d=>{
  const at=([x,y])=>[x+axis[1]*d,y-axis[0]*d];
  return api.profile(planes,{start:at(pts[0]),end:at(pts[3]),length:z.to-z.from}).map(([u,y])=>[z.from+u,y]);
 };
 const top=section(0);
 host.join={id,from:z.from,to:z.to,floors:z.floors,top};
 // On a hip the highest obstruction in the strip is inside the footprint.
 if(z.roof==='hip')host.join.obstruction=section(Math.min(h.r.clearance,z.depth/2));
 const block={...z,id,axis,pts,planes,walls:[]};
 for(let i=0;i<3;i++){
  const start=pts[i],end=pts[i+1],length=Math.hypot(end[0]-start[0],end[1]-start[1]);
  const prev=h.walls.at(-1),offset=prev.offset+prev.length;
  const ground=[start,end].map(p=>-h.c.base-p[1]*h.c.grade/100);
  const w={index:h.walls.length,start,end,length,ground,margins:[h.r.corner,h.r.corner],offset,block:id,floors:z.floors,roof:z.roof};
  w.top=api.profile(planes,w);
  block.walls.push(w.index);
  h.walls.push(w);
 }
 h.blocks.push(block);
}
export function attach(h,api){
 const list=h.c.wings;
 check(Array.isArray(list)&&list.length<=h.pts.length-1,'Крылья задаются массивом по граням');
 check(!list.length||h.c.composition!=='legacy'||h.c.fixed!==null,'Исходная сетка не поддерживает крылья');
 h.blocks=[];
 for(const z of list)appendWing(h,z,api);
 h.storeys=Array.from({length:h.c.floors},(_,i)=>{
  const pts=h.pts.flatMap((p,j)=>{
   const b=h.blocks.find(b=>b.wall===j&&b.floors>i);
   return b?[p,...b.pts]:[p];
  });
  return {floor:i+1,pts,area:signedArea(pts)};
 });
 const xs=h.storeys[0].pts.map(p=>p[0]),ys=h.storeys[0].pts.map(p=>p[1]);
 const left=Math.min(...xs),right=Math.max(...xs);
 h.extent={left,right,width:right-left,depth:Math.max(...ys)};
}
export function wallBase(w,ground){
 const [g,k]=ground||w.floor===2?w.ground:[0,0],pts=[[0,g]];
 if(w.join){
  const {from,to,top}=w.join,y=u=>g+(k-g)*u/w.length;
  pts.push([from,y(from)],...top,[to,y(to)]);
 }
 return [...pts,[w.length,k]];
}
// Intersect the actual piecewise linear roof with the required sill level.
export function blocked(w,bottom,margin,clearance){
 if(!w.join)return null;
 const top=w.join.obstruction??w.join.top,xs=[],cut=bottom-clearance;
 if(!top.some(p=>p[1]>cut+eps))return null;
 for(let i=0;i<top.length;i++){
  const [x,y]=top[i];
  if(y>=cut-eps)xs.push(x);
  if(!i)continue;
  const [u,v]=top[i-1];
  if((y-cut)*(v-cut)<0)xs.push(u+(x-u)*(cut-v)/(y-v));
 }
 return xs.length?[Math.min(...xs)-margin,Math.max(...xs)+margin]:null;
}
export function contactArea(w,base,level,from=0,to=w.length){
 if(!w.join)return 0;
 const {top}=w.join;
 let sum=0;
 for(let i=1;i<top.length;i++){
  const [x,y]=top[i-1],[u,v]=top[i];
  const clamp=t=>Math.max(0,Math.min(level,t-base));
  const a=Math.max(x,from),b=Math.min(u,to);
  if(b<=a)continue;
  const at=t=>clamp(y+(v-y)*(t-x)/(u-x));
  sum+=(b-a)*(at(a)+at(b))/2;
 }
 return sum;
}
export function lowerMissing(w,floor,u){
 const j=w.join;
 return !!j&&floor===j.floors&&u>=j.from&&u<=j.to;
}
