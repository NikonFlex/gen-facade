import {protocol31} from './synth/rank31.mjs';

export function angle(triangles){
 let total=0,weighted=0;
 for(const [a,b,c] of triangles){
  const [x,y,z]=b.map((v,i)=>v-a[i]),[u,v,w]=c.map((t,i)=>t-a[i]);
  const area=Math.abs(z*u-x*w);
  total+=area;
  weighted+=area*Math.atan2(Math.hypot(y*w-z*v,x*v-y*u),area);
 }
 return total?weighted/total*180/Math.PI:null;
}

export function shapeKey(points,stretch=false,precision=1e6){
 const lo=[0,1].map(i=>Math.min(...points.map(p=>p[i])));
 const size=lo.map((a,i)=>Math.max(...points.map(p=>p[i]))-a);
 if(Math.min(...size)<=0)throw Error('Вырожденная форма');
 const ring=points.map(p=>p.map((x,i)=>(x-lo[i])/(stretch?size[i]:Math.max(...size))));
 const variants=[];
 for(const a of [-1,1])for(const b of [-1,1])for(const swap of [false,true]){
  const coords=ring.map(([x,y])=>swap?[y*a,x*b]:[x*a,y*b]);
  const origin=[0,1].map(i=>Math.min(...coords.map(p=>p[i])));
  const r=coords.map(p=>p.map((x,i)=>Math.round((x-origin[i])*precision)));
  for(const order of [r,r.toReversed()])for(let i=0;i<r.length;i++)
   variants.push(JSON.stringify(order.slice(i).concat(order.slice(0,i))));
 }
 return variants.sort()[0];
}

export function groups(rows){
 const parent=rows.map((_,i)=>i),seen=new Map();
 function root(i){
  while(parent[i]!==i){parent[i]=parent[parent[i]];i=parent[i]}
  return i;
 }
 rows.forEach((row,i)=>row.forEach((value,k)=>{
  const key=JSON.stringify([k,value]);
  if(!seen.has(key))seen.set(key,i);
  const a=root(i),b=root(seen.get(key));
  parent[Math.max(a,b)]=Math.min(a,b);
 }));
 return rows.map((_,i)=>root(i));
}

// Half L1 distance between the empirical joint table and product of its margins.
export function dependence(x,y){
 if(!x.length||x.length!==y.length)throw Error('Несопоставимые столбцы');
 const a=new Map(),b=new Map(),table=new Map();
 const inc=(m,k)=>m.set(k,(m.get(k)??0)+1);
 for(let i=0;i<x.length;i++){
  inc(a,x[i]);inc(b,y[i]);
  if(!table.has(x[i]))table.set(x[i],new Map());
  inc(table.get(x[i]),y[i]);
 }
 let delta=0;
 for(const [u,n] of a)for(const [v,m] of b)
  delta+=Math.abs((table.get(u).get(v)??0)*x.length-n*m);
 return delta/(2*x.length*x.length);
}

const area=([x,y],[u,v])=>(u-x)*(y+v)/2;
const integral=top=>top.slice(1).reduce((s,p,i)=>s+area(top[i],p),0);
function height(top,x){
 const i=top.findIndex(p=>p[0]>=x);
 if(!i)return top[0][1];
 if(i<0)return top.at(-1)[1];
 const [a,b]=top[i-1],[u,v]=top[i];
 return b+(x-a)*(v-b)/(u-a);
}

// Exact integral of the lower of two piecewise linear wall tops.
export function overlapDistance(left,right){
 for(const top of [left,right]){
  if(top.length<2||top[0][0]!==0||top.some(([x,y],i)=>!Number.isFinite(x)||!(y>0)||i&&x<=top[i-1][0]))
   throw Error('Ожидается возрастающая граница стены');
 }
 const [a,b]=[left,right].map(t=>t.map(([x,y])=>[x-t.at(-1)[0]/2,y]));
 const half=Math.min(a.at(-1)[0],b.at(-1)[0]);
 const knots=[...new Set([...a,...b].map(p=>p[0]).filter(x=>Math.abs(x)<=half))].sort((x,y)=>x-y);
 let intersection=0;
 for(let i=1;i<knots.length;i++){
  const l=knots[i-1],r=knots[i];
  const aa=height(a,l),ab=height(a,r),ba=height(b,l),bb=height(b,r);
  const p=[l,Math.min(aa,ba)],q=[r,Math.min(ab,bb)];
  if((aa-ba)*(ab-bb)<0){
   const t=(aa-ba)/(aa-ba-ab+bb),mid=[l+t*(r-l),aa+t*(ab-aa)];
   intersection+=area(p,mid)+area(mid,q);
  }else intersection+=area(p,q);
 }
 return 1-intersection/(integral(a)+integral(b)-intersection);
}

export function selectShape(pool){
 const rows=[],used=new Set();
 while(rows.length<protocol31.count){
  const available=pool.filter(x=>!used.has(x.signature));
  if(!available.length)break;
  const best=Math.max(...available.map(r=>r.score));
  const options=available.filter(r=>r.score>=best-(rows.length ? .05 : 0))
   .map(r=>({r,d:rows.length?Math.min(...rows.map(y=>overlapDistance(y.top,r.top))):0}));
  // Equal ratios (e.g. 3/4) can differ by one ulp under different tessellations.
  const key=d=>Math.round(d*1e12);
  options.sort((a,b)=>key(b.d)-key(a.d)||b.r.score-a.r.score||a.r.id-b.r.id);
  const pick=options[0].r;
  rows.push(pick);used.add(pick.signature);
 }
 return {rows,missing:protocol31.count-rows.length};
}

// Five times the L1 count error avoids ties that depend on floating point rounding.
export function allocate(ids,profiles){
 const histogram=indices=>{
  const counts=new Map();
  for(const i of indices)counts.set(profiles[i],(counts.get(profiles[i])??0)+1);
  return counts;
 };
 const indices=ids.map((_,i)=>i),total=histogram(indices);
 const candidates=Object.entries(Object.groupBy(indices,i=>ids[i]))
  .map(([id,is])=>({id:Number(id),counts:histogram(is)}));
 const chosen=new Set(),sizes=new Map();
 function gain(candidate){
  let improvement=0;
  for(const [k,n] of candidate.counts){
   const current=sizes.get(k)??0,target=total.get(k);
   if(current+n>=target)return -Infinity;
   improvement+=Math.abs(5*current-target)-Math.abs(5*(current+n)-target);
  }
  return improvement;
 }
 while(true){
  let best=null,delta=0;
  for(const c of candidates){
   if(chosen.has(c.id))continue;
   const d=gain(c);
   if(d>delta){best=c;delta=d}
  }
  if(!best)break;
  chosen.add(best.id);
  for(const [k,n] of best.counts)sizes.set(k,(sizes.get(k)??0)+n);
 }
 return ids.map(id=>chosen.has(id));
}

export function purge(rows,held){
 const b=rows.filter(r=>held.has(r.card));
 const shapes=new Set(b.map(r=>r.shape)),volumes=new Set(b.map(r=>r.volume));
 return rows.map(r=>{
  if(held.has(r.card))return 'B';
  return shapes.has(r.shape)||volumes.has(r.volume)?'Q':'A';
 });
}
