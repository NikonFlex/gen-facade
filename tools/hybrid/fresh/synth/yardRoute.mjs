// Plan in metres on the right, then reflect candidates across the building axis.
import {inside,overlaps} from './yardGeometry.mjs';

export const radius=.46;
const mix=(p,q,t)=>p.map((x,j)=>x+(q[j]-x)*t);
const distance=(p,q)=>Math.hypot(p[0]-q[0],p[1]-q[1]);
function rounded(points,bend){
 const path=[points[0]];
 for(let i=1;i<points.length-1;i++){
  const p=points[i],a=points[i-1],b=points[i+1];
  const r=Math.min(bend,.44*distance(p,a),.44*distance(p,b));
  const start=mix(p,a,r/distance(p,a)),end=mix(p,b,r/distance(p,b));
  for(let n=0;n<=8;n++){
   const t=n/8;
   path.push(mix(mix(start,p,t),mix(p,end,t),t));
  }
 }
 return [...path,points.at(-1)];
}

// The same cross sections drive the pavement mesh and its collision envelopes.
export function paving(route){
 const sections=route.map((p,i)=>{
  const a=route[i-1]??p,b=route[i+1]??p;
  const k=radius/distance(a,b),dx=(b[1]-a[1])*k,dz=(a[0]-b[0])*k;
  return [[p[0]+dx,p[1]+dz],[p[0]-dx,p[1]-dz]];
 });
 return sections.slice(1).map(([a,b],i)=>{
  const [c,d]=sections[i],vertices=[c,d,b,a];
  const xs=vertices.map(p=>p[0]),zs=vertices.map(p=>p[1]);
  return {vertices,box:[Math.min(...xs),Math.min(...zs),Math.max(...xs),Math.max(...zs)]};
 });
}
export function checkRoute({ring,route,zones,lawn}){
 const {entry,retreat,parking,link}=zones;
 const [x,z]=route[0]??[],[a,b]=route.at(-1)??[];
 if(route.length<3||![entry[0],entry[2]].includes(x)||z-radius<entry[1]||z+radius>entry[3]||
    a<retreat[0]||a>retreat[2]||b<retreat[1]||b>retreat[3]||
    !(a===retreat[0]||a===retreat[2]||b===retreat[3]))throw Error('Разрыв дорожки у входа или площадки');
 if(parking[3]!==ring[0][1]||link[1]<parking[1]||link[3]>parking[3]||
   !(link[0]===parking[2]&&link[2]===entry[0]||link[2]===parking[0]&&link[0]===entry[2]))
  throw Error('Разрыв дорожки к машине');
 const boxes=clearStrip(ring,zones,lawn,route);
 if(!boxes)throw Error('Дорожка пересекает границу или занятую зону');
 return boxes;
}

function clearStrip(ring,zones,lawn,route){
 const avoid=[...Object.values(zones),lawn];
 const boxes=paving(route).map(s=>s.box);
 return boxes.every(box=>inside(ring,box)&&avoid.every(other=>!overlaps(box,other)))?boxes:null;
}

function candidates(ring,style,base,mirror,terraced){
 const [left,,end]=base.house;
 const flip=x=>mirror?left+end-x:x;
 const box=([x,z,u,v])=>mirror?[flip(u),z,flip(x),v]:[x,z,u,v];
 const fits=r=>inside(ring,box(r));
 const street=flip(ring[mirror?1:0][0]);
 const [near,foot,far,gate]=box(base.entry);
 const limit=Math.min(3.6,near-1.75);
 // Pull the car towards the outer third of the frontage if the whole bay fits.
 let right=Math.max(-3,3.6+street*.53);
 while(right<limit&&!fits([right-3.8,3.1,right,gate]))right+=.25;
 right=Math.min(limit,right);
 const parking=box([right-3.4,3.35,right,gate]),link=box([right,4,near,5]);
 const lawnStart=Math.max(9,far+1.75);
 const lawn=box([lawnStart,4.5,lawnStart+3,7.5]);
 if(!inside(ring,parking)||!inside(ring,link)||!inside(ring,lawn))return [];
 const picks=new Map();
 function offer(cx,cz,lane,lateral,score){
  const key=lateral?'side':'rear';
  const near=cz-Math.abs(cx-(lane-5))*.1;
  if(score<=(picks.get(key)?.score??-Infinity)&&
     (lateral||near<=(picks.get('near')?.near??-Infinity)))return;
  const retreat=box([cx-3,cz-2,cx+3,cz+2]);
  const zones={...base,parking,link,retreat};
  const bend=terraced ? .85 : style.regular?1.05:style.soft?3.6:2.55;
  const branch=Math.max(3.05,foot+.65);
  const points=[[far,branch],[lane,branch]];
  if(lateral)points.push([lane,cz+2]);
  else{
   if(!terraced&&!style.regular)points.push([lane-.52*(lane-13),-4.5]);
   points.push([lane,cz],[cx+3,cz]);
  }
  const route=rounded(points,bend).map(([x,z])=>[flip(x),z]);
  const plan={zones,lawn,route};
  if(!clearStrip(ring,zones,lawn,route))return;
  const record={score,near,plan};
  if(score>(picks.get(key)?.score??-Infinity))picks.set(key,record);
  if(!lateral&&near>(picks.get('near')?.near??-Infinity))picks.set('near',record);
 }
 // A side court needs enough depth for the rear border and space beyond the deck.
 if(!terraced)for(let cx=16;cx<=24;cx+=.5){
  for(let z=-3;z>=-9;z-=1){
   if(!fits([cx-4,z-5,cx+4,3.6]))continue;
   offer(cx,z,cx,true,14+(cx-16)*.5-Math.abs(z+5+style.left*.4)*.3);
  }
 }
 // Test the whole flank, including notches, before fitting the rear turn.
 for(let z=-12;z>=Math.min(...ring.map(p=>p[1]))+4;z-=.5){
  let lane=12.95;
  while(lane<19&&fits([12,z-.65,lane+1.05,3.6]))lane+=.5;
  lane=12.95+(lane-12.95)*(style.soft ? .78 : .58);
  for(let cx=1;cx<=lane-5;cx+=.5){
   if(!fits([cx-3.6,z-3.95,cx+3.6,z+2.55]))continue;
   const score=(lane-12)*.85+(-z-12)*.72-Math.abs(cx-(5+style.left*.7))*.4;
   offer(cx,z,lane,false,score);
  }
 }
 return [...new Set(picks.values())];
}

export function routeOptions(ring,style,base,terraced=false){
 // On a symmetric lot place the car on the right, with a left-hand garden path.
 const options=[true,false].flatMap(mirror=>candidates(ring,style,base,mirror,terraced));
 if(!options.length)throw Error('Нет места для площадки с дорожкой');
 return options.sort((a,b)=>b.score-a.score).map(o=>o.plan);
}
export function routePlan(...args){
 return routeOptions(...args)[0];
}
