// Plan in metres on the right, then reflect candidates across the building axis.
import {inside,overlaps} from './yardGeometry.mjs';

export const radius=.46;
export const yardSite={gate:6,depth:9,width:1.3,gateWidth:1.6};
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
function access(ring,{parking,entry,porch,link}){
 const [[left,z],[right,end]]=ring;
 const gate=(entry[0]+entry[2])/2,gap=yardSite.gateWidth/2+.05;
 return z===yardSite.depth&&end===z&&parking[3]===z&&entry[3]===z&&entry[1]===porch[3]&&
  entry[0]>=porch[0]&&entry[2]<=porch[2]&&gate-gap>left&&gate+gap<right&&
  parking[0]>left&&parking[2]<right&&(parking[2]<gate-gap||parking[0]>gate+gap)&&parking[2]-parking[0]>=3.4-1e-8&&
  parking[3]-parking[1]>=5.65-1e-8&&link[1]>=entry[1]&&link[3]<=entry[3]&&
  link[3]-link[1]>=1&&link[1]>=parking[1]&&link[3]<=parking[3]&&
  (link[0]===parking[2]&&link[2]===entry[0]||link[2]===parking[0]&&link[0]===entry[2]);
}
export function checkRoute({ring,route,zones,lawn,reserved=[]}){
 const {entry,retreat}=zones;
 const [x,z]=route[0]??[],[a,b]=route.at(-1)??[];
 if(route.length<3||![entry[0],entry[2]].includes(x)||z-radius<entry[1]||z+radius>entry[3]||
    a<retreat[0]||a>retreat[2]||b<retreat[1]||b>retreat[3]||
    !(a===retreat[0]||a===retreat[2]||b===retreat[3]))throw Error('Разрыв дорожки у входа или площадки');
 if(!access(ring,zones))
  throw Error('Разрыв дорожки к машине');
 const boxes=clearStrip(ring,zones,[lawn,...reserved],route);
 if(!boxes)throw Error('Дорожка пересекает границу или занятую зону');
 return boxes;
}

function clearStrip(ring,zones,otherBoxes,route){
 const avoid=[...Object.values(zones),...otherBoxes];
 const boxes=paving(route).map(s=>s.box);
 return boxes.every(box=>inside(ring,box)&&avoid.every(other=>!overlaps(box,other)))?boxes:null;
}

function available(ring,boxes){
 return boxes.every((r,i)=>inside(ring,r)&&!boxes.slice(0,i).some(b=>overlaps(r,b)));
}

function frontage(ring,base,mirror){
 const [left,,end]=base.house;
 const flip=x=>mirror?left+end-x:x;
 const box=([x,z,u,v])=>mirror?[flip(u),z,flip(x),v]:[x,z,u,v];
 const fits=r=>inside(ring,box(r));
 const street=flip(ring[mirror?1:0][0]);
 const [near,foot,far,gate]=box(base.entry);
 const limit=near-1.75;
 const preferred=Math.min(3.6,limit);
 // Pull the car towards the outer third of the frontage if the whole bay fits.
 let right=Math.max(-3,3.6+street*.53);
 while(right<preferred&&!fits([right-3.8,3.1,right,gate]))right+=.25;
 right=Math.min(preferred,right);
 // Keep the original bay when possible. A narrowing frontage can force it inwards.
 while(right<limit&&(right-3.4<=street||!fits([right-3.4,3.35,right,gate])))
  right=Math.min(limit,right+.25);
 const parking=box([right-3.4,3.35,right,gate]);
 // Reuse the shared coordinates. Reflecting x twice can move a joint by one ulp.
 const link=mirror?[base.entry[2],4,parking[0],5]:[parking[2],4,base.entry[0],5];
 const lawnStart=Math.max((left+end)/2+3,far+1.75);
 const lawn=box([lawnStart,4.5,lawnStart+3,7.5]);
 const {reserved=[],...main}=base;
 const fixed={...main,parking,link};
 if(!access(ring,fixed)||!available(ring,[...Object.values(fixed),lawn,...reserved]))return null;
 return {fixed,reserved,lawn,box,flip,fits,foot,far};
}

function courts({house},style,{terraced,fits,ring},offer){
 const [left,back,end]=house;
 // A side court needs enough depth for the rear border and space beyond the deck.
 if(!terraced)for(let cx=end+4;cx<=end+12;cx+=.5){
  for(let z=-3;z>=-9;z-=1){
   if(!fits([cx-4,z-5,cx+4,3.6]))continue;
   offer([cx,z],cx,true,14+(cx-end-4)*.5-Math.abs(z+5+style.left*.4)*.3);
  }
 }
 // Test the whole flank, including notches, before fitting the rear turn.
 for(let z=Math.min(-12,back-3);z>=Math.min(...ring.map(p=>p[1]))+4;z-=.5){
  const start=end+.95;
  let lane=start;
  while(lane<end+7&&fits([end,z-.65,lane+1.05,3.6]))lane+=.5;
  lane=start+(lane-start)*(style.soft ? .78 : .58);
  for(let cx=left+1;cx<=lane-5;cx+=.5){
   if(!fits([cx-3.6,z-3.95,cx+3.6,z+2.55]))continue;
   const score=(lane-end)*.85+(-z-12)*.72-Math.abs(cx-((left+end)/2-1+style.left*.7))*.4;
   offer([cx,z],lane,false,score);
  }
 }
}

function candidates(ring,style,base,{mirror,terraced}){
 const front=frontage(ring,base,mirror);
 if(!front)return [];
 const {fixed,reserved,lawn,box,flip,fits,foot,far}=front;
 const end=base.house[2];
 const picks=new Map();
 function offer([cx,cz],lane,lateral,score){
  const key=lateral?'side':'rear';
  const near=cz-Math.abs(cx-(lane-5))*.1;
  if(score<=(picks.get(key)?.score??-Infinity)&&
     (lateral||near<=(picks.get('near')?.near??-Infinity)))return;
  const retreat=box([cx-3,cz-2,cx+3,cz+2]);
  if([...Object.values(fixed),lawn,...reserved].some(r=>overlaps(r,retreat)))return;
  const zones={...fixed,retreat};
  const bend=terraced ? .85 : style.regular?1.05:style.soft?3.6:2.55;
  const branch=Math.max(3.05,foot+.65);
  const points=[[far,branch],[lane,branch]];
  if(lateral)points.push([lane,cz+2]);
  else{
   if(!terraced&&!style.regular)points.push([lane-.52*(lane-end-1),-4.5]);
   points.push([lane,cz],[cx+3,cz]);
  }
  const route=rounded(points,bend).map(([x,z])=>[flip(x),z]);
  route[0][0]=fixed.entry[mirror?0:2];
  if(!lateral)route.at(-1)[0]=retreat[mirror?0:2];
  const plan={zones,lawn,route};
  if(reserved.length)plan.reserved=reserved;
  if(!clearStrip(ring,zones,[lawn,...reserved],route))return;
  const record={score,near,plan};
  if(score>(picks.get(key)?.score??-Infinity))picks.set(key,record);
  if(!lateral&&near>(picks.get('near')?.near??-Infinity))picks.set('near',record);
 }
 courts(base,style,{terraced,fits,ring},offer);
 return [...new Set(picks.values())];
}

export function routeOptions(ring,style,base,terraced=false){
 // On a symmetric lot place the car on the right, with a left-hand garden path.
 const options=[true,false].flatMap(mirror=>candidates(ring,style,base,{mirror,terraced}));
 if(!options.length)throw Error('Нет места для площадки с дорожкой');
 return options.sort((a,b)=>b.score-a.score).map(o=>o.plan);
}
export function routePlan(...args){
 return routeOptions(...args)[0];
}
