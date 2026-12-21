// Fixed research house. All distances are horizontal projections in metres.
import {alternatives} from './yard.mjs';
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

export function compareYards(h,plot,style,{sign=0,front=0,day=172}={}){
 const door=h.metrics.details[0].items.find(o=>o.kind==='entry');
 if(door?.inner.u!==6||![-1,0,1].includes(sign))throw Error('Нужны вход по оси 6 м и известный рельеф');
 const {samples,gardenBoxes,screens,body,structure,patio,exposure,windowLinks}=yardRays(h);
 const cfg={latitude:60,longitude:30,utc:3,day,front};
 const dirs=samples(48,t=>solar(cfg,24*t)).filter(p=>p.altitude>0).map(p=>p.dir);
 const {ring}=plot;
 const street=samples(21,t=>[ring[0][0]+t*(ring[1][0]-ring[0][0]),1.6-h.c.base,10]);
 return alternatives(plot,style,sign).map(plan=>{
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
  let light=0;
  for(const p of floor)for(const d of dirs)if(!body(p,d)&&!structure(p,d)&&!shade(p,d))light++;
  const [x,z]=route[0];
  const path=route.slice(1).reduce((s,[u,v],i)=>s+Math.hypot(u-route[i][0],v-route[i][1]),
   z+Math.abs(x-door.inner.u));
  return {plan,path,steps:sign?terrainProfile.count:0,street:100*visible/outside,
   view:100*links/inside,sun:100*light/(floor.length*dirs.length)};
 });
}
