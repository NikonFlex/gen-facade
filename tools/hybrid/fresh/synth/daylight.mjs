import {frame} from './details.mjs';
import {basis} from './decks.mjs';
import {phase,blockHit,finishBoxes,screen,siteBoxes,terrainHit} from './shade.mjs';
import {interior,partitionClear,pointInPlan,hit} from './sightlines.mjs';
import {Constraint,requireRule} from './rules.mjs';
const eps=1e-8;
const check=(v,msg)=>requireRule(v,'Небо · '+msg);
const object=(o,names)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).every(k=>names.includes(k));
function settings(h){
 const v=h.c.daylight;
 check(object(v,['floor','points','transmission','outdoor','sky','step']),'поля');
 const {floor,points,transmission,outdoor,sky='overcast',step=.1}=v;
 const plan=h.metrics.sightlines;
 check(plan?.known&&plan.floor===floor,'нужны перегородки этого этажа или явный пустой массив');
 check(['overcast','uniform'].includes(sky)&&Number.isFinite(step)&&step>=.025&&step<=.25,'модель или шаг');
 check(Number.isFinite(outdoor)&&outdoor>0&&outdoor<=200000&&Number.isFinite(transmission)&&transmission>=0&&transmission<=1,'наружная освещённость и пропускание');
 check(Array.isArray(points)&&points.length&&points.length<=16,'нужно от 1 до 16 точек');
 const ids=new Set(),pts=h.storeys[floor-1].pts;
 for(const p of points){
  check(object(p,['id','x','y','height'])&&typeof p.id==='string'&&p.id.trim()&&p.id.length<=60&&!ids.has(p.id),'имя точки');
  ids.add(p.id);
  const a=[p.x,p.y];
  check([...a,p.height].every(Number.isFinite)&&p.height>0&&p.height<h.c.level&&pointInPlan(pts,a),'точка вне этажа');
  check(!plan.parts.some(part=>hit(part.a,part.b,a,a)),'точка на перегородке');
  for(const [i,b] of pts.entries()){
   const c=pts[(i+1)%pts.length],dx=c[0]-b[0],dy=c[1]-b[1];
   const t=Math.max(0,Math.min(1,((p.x-b[0])*dx+(p.y-b[1])*dy)/(dx*dx+dy*dy)));
   check(Math.hypot(p.x-b[0]-t*dx,p.y-b[1]-t*dy)>=2*step-eps,'слишком близко к стене для этого шага');
  }
 }
 return {floor,points,transmission,outdoor,sky,step,pts,parts:plan.parts};
}
// Relative sky luminance normalized to unit horizontal illuminance.
export const radiance=(sky,sin)=>sky==='overcast'?3*(1+2*sin)/(7*Math.PI):1/Math.PI;
// Project the free aperture at the front of each bar back onto the glass.
// At bar depth each cell is separate. At frame depth only the perimeter remains.
function aperture(ctx,wall,distance,item,cell){
 const {p,base}=ctx,{inner:o}=item;
 const origin=wall.point(0,0);
 const u=(p.x-origin[0])*wall.axis[0]+(p.y-origin[1])*wall.axis[1],z=base+p.height;
 let left=cell.x,right=left+cell.width,low=Math.max(cell.y,z),top=cell.y+cell.height;
 function clip(depth,x1,x2,y1,y2){
  const k=distance/(distance+depth);
  left=Math.max(left,u+(x1-u)*k);right=Math.min(right,u+(x2-u)*k);
  low=Math.max(low,z+(y1-z)*k);top=Math.min(top,z+(y2-z)*k);
 }
 clip(frame.bar,cell.x,right,cell.y,top);
 clip(frame.edge,o.u-o.width/2+frame.edge,o.u+o.width/2-frame.edge,o.b+frame.edge,o.t-frame.edge);
 return {left,low,width:right-left,height:top-low};
}
function integral(ctx,wall,distance,item,cell){
 const {base,step,inside,p,pts,parts,blocked,sky}=ctx;
 const {left,low,width,height}=aperture(ctx,wall,distance,item,cell);
 if(width<=eps)return 0;
 if(height<=eps)return 0;
 const nx=Math.ceil(width/step),ny=Math.ceil(height/step),dx=width/nx,dy=height/ny;
 let total=0;
 // Opposite offsets preserve the cell centroid while sampling both sides
 // of a horizontal canopy shadow and vertical reveal shadows.
 for(let i=0;i<nx;i++)for(let j=0;j<ny;j++){
  const u=phase(j,ny),v=phase(i,nx);
  for(let k=0;k<2;k++){
   const face=wall.point(left+(i+(k?1-u:u))*dx,0);
   if(!interior(pts,inside,face))continue;
   const x=face[0]-p.x,y=face[1]-p.y;
   const z=low+(j+(k?1-v:v))*dy,rise=z-base-p.height;
   if(!partitionClear(parts,inside,face,p.height,z-base))continue;
   const r2=x*x+y*y+rise*rise;
   if(blocked([face[0],z,-face[1]],[x,rise,-y]))continue;
   total+=radiance(sky,rise/Math.sqrt(r2))*rise*distance/(r2*r2);
  }
 }
 return total*dx*dy/2;
}
function measure(h,ctx,p){
 const inside=[p.x,p.y],setup={...ctx,p,inside};
 const {base,outdoor,transmission}=ctx;
 let windowLux=0,exitLux=0;
 const sources=[];
 for(const w of h.walls){
  const wall=basis(w),[a,b]=wall.normal;
  const distance=(w.start[0]-p.x)*a+(w.start[1]-p.y)*b;
  if(distance<=eps)continue;
  for(const [index,d] of h.metrics.details[w.index].items.entries()){
   if(!d.cells.length||d.inner.b<base||d.inner.b>=base+h.c.level)continue;
   const share=d.cells.reduce((sum,c)=>sum+integral(setup,wall,distance,d,c),0);
   const lux=share*outdoor*transmission;
   sources.push({wall:w.index,index,kind:d.kind,lux});
   if(d.kind==='exit')exitLux+=lux;
   else windowLux+=lux;
  }
 }
 const lux=windowLux+exitLux;
 return {...p,lux,windowLux,exitLux,ratio:lux/outdoor,sources};
}
export function daylightStudy(h,includeNeighbours=true){
 const v=settings(h);
 const tests=[...h.platforms,...siteBoxes(h,includeNeighbours),...h.walls.flatMap(w=>finishBoxes(h,w))].map(b=>screen(b,null));
 const blocks=[h,...h.blocks];
 const blocked=(p,d)=>terrainHit(h,p,d)||blocks.some(b=>blockHit(b,p,d))||tests.some(f=>f(p,d));
 const ctx={...v,blocked,base:(v.floor-1)*h.c.level};
 const points=v.points.map(p=>measure(h,ctx,p));
 const {floor,outdoor,transmission,sky,step}=v;
 return {floor,outdoor,transmission,sky,step,points,minimum:Math.min(...points.map(p=>p.lux))};
}

export function fitCover(lib,c,build){
 const g=c.lightGoal;
 check(c.fixed!==null&&c.daylight&&object(g,['minimum','ratios']),'для подбора закрепите проёмы и задайте точки');
 check(!c.roofView||!Object.hasOwn(c.roofView,'target'),'отключите подбор высоты крыши');
 check(c.canopy||Array.isArray(c.decks)&&c.decks.some(d=>d?.cover),'нет навесов');
 const {minimum,ratios}=g,points=c.daylight.points;
 check(Array.isArray(points)&&points.length&&object(minimum,points.map(p=>p?.id))&&
  points.every(p=>p&&Object.hasOwn(minimum,p.id)&&Number.isFinite(minimum[p.id])&&minimum[p.id]>=0),'задайте минимум по каждой точке');
 const [lo,hi]=lib.limits.coverRatio;
 check(Array.isArray(ratios)&&ratios.length&&ratios.length<=16&&ratios.every(v=>Number.isFinite(v)&&v>=lo&&v<=hi)&&
  new Set(ratios).size===ratios.length,'список вылетов');
 const step=c.daylight.step??.1;
 check(step>=.05,'для подбора шаг от 5 см');
 const candidates=[];
 let best=null;
 for(const ratio of ratios){
  try{
   const h=build(lib,{...c,coverRatio:ratio});
   check(h.decks.some(d=>d.cover),'нет навесов');
   const coarse=h.metrics.daylight.points.map(p=>p.lux);
   const fine=daylightStudy({...h,c:{...h.c,daylight:{...c.daylight,step:step/2}}}).points.map(p=>p.lux);
   const shortfall=Math.max(0,...points.map((p,i)=>minimum[p.id]-Math.min(coarse[i],fine[i])));
   const passed=shortfall<=eps;
   candidates.push({ratio,coarse,fine,shortfall,passed});
   if(passed&&(!best||ratio>best.c.coverRatio))best=h;
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   candidates.push({ratio,reason:e.message,passed:false});
  }
 }
 check(best,'нет вылета, удовлетворяющего условиям. '+candidates.map(x=>x.ratio+' · '+(x.reason??'не хватает '+x.shortfall.toFixed(2)+' лк')).join(', '));
 best.metrics.daylight.search={minimum,candidates};
 return best;
}
