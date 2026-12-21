import {distance31} from '../synth/rank31.mjs';
import {overlapDistance} from '../wave32.mjs';

// Fixed by docs/hybrid/gf33/corpus/protocol.md before comparing the four samples.
const fields=['plan','roof','material','applied','garden','plot','grade','neighbours'];
const targets=['plan×roof','material×roof','floors×plan','garden×plot'];
// Profile combinations are already rewarded by the local counts. Only report them.
const pairs=[...targets,'style×material','style×plan','style×roof'];
const mean=xs=>xs.length?xs.reduce((a,b)=>a+b,0)/xs.length:null;
const byKey=(keys,get)=>Object.fromEntries(keys.map(key=>[key,get(key)]));
const volumes=rows=>new Set(rows.map(r=>r.signature)).size;

function labels(r){
 const single=byKey([...fields,'style','floors'],k=>k==='applied'?r.applied:[r[k]]);
 const joint=byKey(pairs,k=>[JSON.stringify(k.split('×').map(name=>r[name]))]);
 return {...single,...joint};
}

function count(table,values){
 for(const [key,list] of Object.entries(values)){
  const bins=table[key]??=new Map();
  for(const x of list)bins.set(x,(bins.get(x)??0)+1);
 }
}

function bonus(values,keys,global,local){
 return mean(keys.map(k=>mean(values[k].map(x=>{
  const reward=table=>1/(1+(table[k]?.get(x)??0));
  return (reward(global)+reward(local))/2;
 }))));
}

function best(available,method,global,local){
 if(method==='B')return available[0];
 let chosen,high=-Infinity;
 for(const option of available){
  const single=bonus(option.values,fields,global,local);
  const coverage=method==='C'?single:(2*single+bonus(option.values,targets,global,local))/3;
  const gain=(option.row.score+3*coverage)/4;
  if(gain>high){high=gain;chosen=option}
 }
 return chosen;
}

// One seeded permutation for A and B. C and D use the same order to break ties.
function shuffle(rows,seed){
 const order=rows.toSorted((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
 for(let i=order.length-1;i>0;i--){
  seed=(Math.imul(seed,1664525)+1013904223)>>>0;
  const j=Math.floor(seed/2**32*(i+1));
  [order[i],order[j]]=[order[j],order[i]];
 }
 return order;
}

function schedule(pool,{styles,quota}){
 const slots=styles.flatMap(style=>[1,2].map(floors=>{
  const rows=pool.filter(r=>r.style===style&&r.floors===floors);
  const address='style='+style+' floors='+floors;
  const n=volumes(rows);
  if(n<quota)throw Error('Дефицит '+address+' объёмов '+n+' из '+quota);
  return {style,address,options:rows.map(row=>({row,values:labels(row)}))};
 }));
 return Array.from({length:quota},()=>slots).flat();
}

function balanced(slots,method){
 const used=new Set(),global={},profiles={};
 return slots.map(({style,address,options},i)=>{
  const local=profiles[style]??={};
  const available=options.filter(o=>!used.has(o.row.signature));
  if(!available.length)throw Error('Дефицит '+method+' '+address+' после '+i+' шагов отбора');
  const {row,values}=best(available,method,global,local);
  used.add(row.signature);
  count(global,values);
  count(local,values);
  return row;
 });
}

function histogram(bins){
 const ns=[...bins.values()],total=ns.reduce((a,b)=>a+b,0);
 const entropy=ns.reduce((h,n)=>h-n/total*Math.log2(n/total),0);
 return {unique:bins.size,entropy,counts:Object.fromEntries(bins)};
}

function diversity(rows){
 const distances=[],shapes=[];
 for(const group of Object.values(Object.groupBy(rows,r=>r.style))){
  for(const [i,a] of group.entries())for(const b of group.slice(0,i)){
   distances.push(distance31(a,b));
   shapes.push(overlapDistance(a.top,b.top));
  }
 }
 return {comparisons:distances.length,distance:mean(distances),silhouette:mean(shapes)};
}

function summary(rows){
 const table={};
 for(const r of rows)count(table,labels(r));
 const describe=k=>histogram(table[k]);
 return {ids:rows.map(r=>r.id),count:rows.length,repeats:rows.length-volumes(rows),
  fields:byKey([...fields,'style','floors'],describe),pairs:byKey(pairs,describe),
  score:mean(rows.map(r=>r.score)),rules:mean(rows.map(r=>r.rules)),balance:mean(rows.map(r=>r.balance)),
  outlets:mean(rows.map(r=>Number(r.outlets>0))),hits:mean(rows.map(r=>Number(r.hits.length>0))),
  ...diversity(rows)};
}

export function select(pool,config){
 const {styles,quota,seed}=config;
 if(!styles.length||new Set(styles).size!==styles.length||!Number.isInteger(quota)||quota<1||!Number.isInteger(seed))
  throw Error('Проверьте профили, квоту и зерно');
 const rows=pool.filter(r=>styles.includes(r.style)&&[1,2].includes(r.floors));
 if(new Set(rows.map(r=>r.id)).size!==rows.length)throw Error('Повтор идентификатора');
 for(const r of rows){
  if(!r.signature||!r.applied.length||!Number.isFinite(r.score))throw Error('Неполный кандидат '+r.id);
 }
 const order=shuffle(rows,seed),slots=schedule(order,config);
 // Run B first so a cross-profile collision also reports the failing quota.
 const picks=byKey(['B','C','D'],method=>balanced(slots,method));
 const used=new Set();
 picks.A=order.filter(r=>{
  if(used.has(r.signature))return false;
  used.add(r.signature);
  return true;
 }).slice(0,slots.length);
 return {rows:picks.D,report:byKey(['A','B','C','D'],method=>summary(picks[method]))};
}
