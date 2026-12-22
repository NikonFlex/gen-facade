import {findRoom,roundMeters} from '../gf5/geometry.mjs';
import {rules} from '../fresh/arch35/facade.mjs';
import {groups} from './composition.mjs';

const grid=.05,eps=1e-7;
const size=o=>[o.width,roundMeters(o.t-o.b)].join('/');

// A common displacement per axis keeps windows above each other. Only
// pairs with deficient clearance request a displacement. Check the entire
// resulting wall separately, including unmoved windows and doors.
function distribute(fixed,indices,level){
 const movable=new Map();
 for(const [i,j] of indices){
  if(!movable.has(i))movable.set(i,new Set());
  movable.get(i).add(j);
 }
 for(const [i,js] of movable){
  const xs=fixed[i],shift=new Map();
  const lines=Object.groupBy([...js],j=>Math.floor(xs[j].b/level));
  for(const line of Object.values(lines)){
   const row=line.map(j=>xs[j]).sort((a,b)=>a.u-b.u);
   let extra=0;
   for(let j=1;j<row.length;j++){
    const a=row[j-1],b=row[j];
    extra=Math.max(extra,rules.pier_min.min+(a.width+b.width)/2-(b.u-a.u));
   }
   if(extra<=eps)continue;
   const step=2*grid*Math.ceil((extra-eps)/(2*grid));
   row.forEach((a,j)=>shift.set(a.u,step*(j-(row.length-1)/2)));
  }
  for(const j of js)xs[j].u=roundMeters(xs[j].u+(shift.get(xs[j].u)??0));
 }
}

export function candidates(base,tolerance){
 const {fixed,rooms,level}=base.input;
 const singles=[],linked=[],types=new Map();
 for(const [i,xs] of fixed.entries()){
  const living=j=>findRoom(rooms,level,i,xs[j]).use==='living';
  for(const js of groups(xs,level,tolerance)){
   if(js.every(living))linked.push(js.map(j=>[i,j]));
   for(const j of js.filter(living)){
    singles.push([[i,j]]);
    const key=size(xs[j]);
    if(!types.has(key))types.set(key,[]);
    types.get(key).push([i,j]);
   }
  }
 }
 const list=[],seen=new Set();
 function offer(kind,indices,dw,up){
  const project=structuredClone(base);
  project.yard.garden='3';
  for(const [i,j] of indices){
   const o=project.input.fixed[i][j];
   o.width=roundMeters(o.width+dw);
   o.t=roundMeters(o.t+up);
  }
  if(kind==='spread')distribute(project.input.fixed,indices,level);
  const key=JSON.stringify(project.input.fixed);
  if(seen.has(key))return;
  seen.add(key);
  list.push({kind,indices,dw,up,project});
 }
 for(const js of singles)offer('single',js,.1,0);
 for(const js of linked)offer('wall',js,.1,0);
 for(const js of types.values()){
  for(const dw of [0,.1,.2])for(const up of [0,.05,.1,.2]){
   if(!dw&&!up)continue;
   offer('type',js,dw,up);
   if(dw)offer('spread',js,dw,up);
  }
 }
 return list;
}

export function choose(rows,target){
 const base=rows[0].result;
 let best;
 for(const [index,{result:r,issues,edit}] of rows.entries()){
  if(!r.ok||issues.length||r.flags.some((pass,i)=>pass===false&&base.flags[i]!==false))continue;
  const gain=100*(r.lux/base.lux-1);
  const s=+(30*Number(r.garden)+70*Math.max(0,Math.min(1,gain/target))).toFixed(7);
  const a=r.a;
  if(!best||s>best.s||s===best.s&&(a>best.a||a===best.a&&edit<best.edit-eps))
   best={index,s,a,edit};
 }
 return best;
}
