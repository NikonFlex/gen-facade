import {basis,facing} from './decks.mjs';
import {blockHit,finishBoxes,screen,siteBoxes} from './shade.mjs';
import {hit,interior,pointInPlan} from './sightlines.mjs';
import {requireRule} from './rules.mjs';
const eps=1e-8;
const check=(ok,msg)=>requireRule(ok,'Обзор · '+msg);
const between=(x,a,b)=>a+eps<x&&x<b-eps;
const point=p=>Array.isArray(p)&&p.length===3&&p.every(v=>Number.isFinite(v)&&Math.abs(v)<1000);
const mix=(a,b,t)=>a+(b-a)*t;
function setup(h){
 const v=h.c.viewStudy;
 check(v&&typeof v==='object'&&Object.keys(v).every(k=>['floor','wall','eye','observers','deck','step','curtain'].includes(k)),'поля');
 const {floor,wall,eye,observers:given=[],deck=null,step=.2,curtain=0}=v,w=h.walls[wall];
 check(Number.isInteger(wall)&&w&&Number.isInteger(floor)&&floor>0&&floor<=(w.floors??h.c.floors),'стена и этаж');
 check(point(eye)&&eye[1]>eps&&between(eye[2],0,h.c.level),'точка внутри');
 check(Number.isFinite(curtain)&&curtain>=0&&curtain<=1&&Number.isFinite(step)&&step>=.05&&step<=1,'штора или шаг');
 const observers=given==='approach'&&wall===0&&h.metrics.approach?h.metrics.approach.yard.map(([x,v])=>[x,v,h.metrics.approach.site.eye-h.c.base]):given;
 check(Array.isArray(observers)&&observers.length<=256&&(observers.length||deck!==null),'нужны наблюдатели или настил');
 const d=deck===null?null:h.decks[deck];
 check(deck===null||Number.isInteger(deck)&&d?.floor===floor&&(d.wall===wall||d.across===wall),'настил этой стены и этажа');
 const base=(floor-1)*h.c.level,pts=h.storeys[floor-1].pts,{point:at}=basis(w);
 const inside=at(eye[0],-eye[1]);
 check(pointInPlan(pts,inside),'точка вне этажа');
 const plan=h.metrics.sightlines?.floor===floor?h.metrics.sightlines:null;
 const boxes=[...h.platforms,...siteBoxes(h),...h.walls.flatMap(w=>finishBoxes(h,w))].map(b=>screen(b,null,1-eps));
 return {w,floor,eye,observers,step,curtain,d:d&&facing(d,wall),base,pts,inside,at,plan,boxes};
}
function trace(h,c,target){
 const {w,eye,at,inside,base,pts,plan,boxes,curtain}=c;
 const [x,v,y]=target,t=eye[1]/(v+eye[1]),u=mix(eye[0],x,t),z=mix(eye[2]+base,y,t);
 const out={target,u,z};
 const end=state=>({...out,state});
 if(!between(u,0,w.length))return end('outside');
 const face=at(u,0);
 if(!interior(pts,inside,face))return end('outside');
 if(!between(z,base,base+h.c.level))return end('opaque');
 const item=h.metrics.details[w.index].items.find(o=>o.cells.some(a=>between(u,a.x,a.x+a.width)&&between(z,a.y,a.y+a.height)));
 if(!item)return end('opaque');
 out.through=item.kind;
 const [X,Z]=at(x,v),p=[face[0],z,-face[1]],dir=[X-p[0],y-z,-Z-p[2]];
 if([h,...h.blocks].some(b=>blockHit(b,p,dir,1-eps)))return end('building');
 if(boxes.some(test=>test(p,dir)))return end('object');
 for(const part of plan?.known?plan.parts:[]){
  const r=hit(inside,face,part.a,part.b);
  if(!r)continue;
  const height=mix(eye[2],z-base,r.t);
  if(r.along||!part.doors.some(d=>between(r.u*part.length,d.from,d.to)&&between(height,d.bottom,d.top)))return end('partition');
 }
 out.unshaded=plan?.known?'clear':'unknown';
 if(z>=mix(item.inner.t,item.inner.b,curtain)-eps)return end('curtain');
 return end(out.unshaded);
}
function summary(rays){
 const count=fn=>rays.filter(fn).length;
 return {total:rays.length,clear:count(r=>r.state==='clear'),unknown:count(r=>r.state==='unknown'),
  open:count(r=>r.unshaded==='clear'),window:count(r=>r.state==='clear'&&r.through==='window'),
  exit:count(r=>r.state==='clear'&&r.through==='exit')};
}
function surface(h,c){
 const {d,step}=c,cols=Math.ceil(d.span/step),rows=Math.ceil(d.projection/step);
 const du=d.span/cols,dv=d.projection/rows,left=d.u-d.span/2;
 const rays=[];
 for(let j=0;j<rows;j++)for(let i=0;i<cols;i++)rays.push(trace(h,c,[left+(i+.5)*du,(j+.5)*dv,d.base+1e-6]));
 const m=h.metrics.decks[d.id],door=d.wall===m.wall?m:m.other;
 const stats=summary(rays);
 return {id:d.id,door:door.door,threshold:door.threshold,cols,rows,du,dv,left,rays,...stats,
  area:stats.unknown?null:stats.clear*du*dv};
}
export function views(h){
 const c=setup(h),{w,eye,base,at}=c;
 const observers=c.observers.map(p=>{
  check(point(p)&&p[1]>eps,'наружная точка');
  const [X,depth]=at(p[0],p[1]);
  check(p[2]>-h.c.base-Math.max(depth,0)*h.c.grade/100,'точка ниже грунта');
  check(!c.boxes.some(test=>test([X,p[2],-depth],[0,0,0])),'точка в преграде');
  for(const b of [h,...h.blocks]){
   check(pointInPlan(b.pts,[X,depth])===false||b.planes.some(([a,k,y])=>p[2]>a*X+k*depth+y+eps),'точка в доме');
  }
  return trace(h,c,p);
 });
 return {wall:w.index,floor:c.floor,length:w.length,eye:[eye[0],-eye[1],eye[2]+base],curtain:c.curtain,
  plan:!!c.plan?.known,observers,street:summary(observers),deck:c.d?surface(h,c):null};
}
export function viewImage(h){
 const r=h.metrics.views,d=r.deck,[x,y]=r.eye;
 const us=[x,0,r.length,...r.observers.map(o=>o.target[0])],left=Math.min(...us)-.3;
 const width=Math.max(...us)-left+.3,depth=Math.max(d?d.rows*d.dv:0,...r.observers.map(o=>o.target[1]))-y+.6;
 const ink=s=>s==='clear'?'#157763':s==='unknown'?'#c08824':'#bac6ce';
 const blocks=d?.rays.map(({target:[u,v],state})=>'<rect x="'+(u-d.du/2)+'" y="'+(v-d.dv/2)+'" width="'+d.du+'" height="'+d.dv+'" fill="'+ink(state)+'"/>').join('')??'';
 const rays=r.observers.map(({target:[u,v],state})=>'<path d="M'+x+' '+y+'L'+u+' '+v+'" stroke="'+ink(state)+'" stroke-width=".04"/><circle cx="'+u+'" cy="'+v+'" r=".11" fill="'+ink(state)+'"/>').join('');
 const wall=h.metrics.details[r.wall].items.map(o=>o.cells.filter(a=>a.y>(r.floor-1)*h.c.level&&a.y<r.floor*h.c.level).map(a=>
  '<path d="M'+a.x+' 0h'+a.width+'" stroke="#8bd3e8" stroke-width=".12"/>').join('')).join('');
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[left,y-.3,width,depth].join(' ')+'">'+blocks+rays+
  '<circle cx="'+x+'" cy="'+y+'" r=".13" fill="#192d3e"/><path d="M0 0H'+r.length+'" stroke="#192d3e" stroke-width=".16"/>'+wall+'</svg>';
}
