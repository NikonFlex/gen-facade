// All distances are horizontal projections in metres.
import {alternatives} from './yard.mjs';
import {overlaps} from './yardGeometry.mjs';
import {yardRays} from './yardRays.mjs';
import {solar} from './shade.mjs';
import {level,terrainProfile} from './yardTerrain.mjs';

const directions={path:1,street:1,sun:-1,view:-1};
export function chooseYard(rows,priority){
 if(!Object.hasOwn(directions,priority)||!rows.length)throw Error('Нет вариантов или неизвестный приоритет');
 // Lexicographic minimisation excludes dominated ties without weights.
 const order=[priority,...Object.keys(directions).filter(k=>k!==priority)];
 return rows.reduce((a,b)=>{
  for(const key of order)if(a[key]!==b[key])return directions[key]*(a[key]-b[key])<0?a:b;
  return a;
 });
}

export function context(h,ring,front){
 if(!h.metrics.neighbours)return;
 if(h.c.plot.front!=null&&h.c.plot.front!==front)throw Error('Согласуйте азимут входа дома и сада');
 const xs=ring.map(p=>p[0]),ys=ring.map(p=>-p[1]);
 const bounds=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
 if(h.metrics.neighbours.volumes.some(n=>overlaps(n.bounds,bounds)))
  throw Error('Сосед пересекает габарит выбранного участка');
}
function sunshine(floor,dirs,{body,structure,without},shade){
 let light=0,bare=0;
 for(const p of floor)for(const d of dirs){
  if(body(p,d)||without(p,d)||shade(p,d))continue;
  bare++;
  if(structure===without||!structure(p,d))light++;
 }
 const total=floor.length*dirs.length;
 return {sun:100*light/total,sunWithoutNeighbours:100*bare/total};
}
export function compareYards(h,plot,style,{sign=0,front=h.c.plot?.front??0,day=172}={}){
 context(h,plot.ring,front);
 const door=h.metrics.details[0].items.find(o=>o.kind==='entry');
 if(!door||![-1,0,1].includes(sign))throw Error('Нужны главный вход и известный рельеф');
 const rays=yardRays(h),{samples,gardenBoxes,screens,patio,exposure,windowLinks}=rays;
 const cfg={latitude:60,longitude:30,utc:3,day,front};
 const dirs=samples(48,t=>solar(cfg,24*t)).filter(p=>p.altitude>0).map(p=>p.dir);
 const {ring}=plot;
 const street=samples(21,t=>[ring[0][0]+t*(ring[1][0]-ring[0][0]),1.6-h.c.base,10]);
 return alternatives(plot,style,sign,h).map(plan=>{
  const {route,zones:{retreat}}=plan;
  const boxes=gardenBoxes(style,plan);
  const height=level(retreat[1],sign);
  if(sign){
   // Continuous opaque riser approximation, including the stair opening.
   const xs=ring.map(p=>p[0]),min=Math.min(...xs),max=Math.max(...xs);
   boxes.push({center:[(min+max)/2,height/2-h.c.base,terrainProfile.wall],
    size:[max-min,Math.abs(height),.02]});
  }
  const blocked=screens(boxes,1-1e-8),shade=screens(boxes);
  const top=sign?height+.012:.12;
  const seats=patio(retreat,1.2,top),floor=patio(retreat,.001,top);
  const [outside,,visible]=exposure(street,seats,blocked);
  const [inside,,links]=windowLinks(seats,blocked);
  const [x,z]=route[0];
  const path=route.slice(1).reduce((s,[u,v],i)=>s+Math.hypot(u-route[i][0],v-route[i][1]),
   z+Math.abs(x-door.inner.u));
  return {plan,path,steps:sign?terrainProfile.count:0,street:100*visible/outside,
   view:100*links/inside,...sunshine(floor,dirs,rays,shade)};
 });
}
