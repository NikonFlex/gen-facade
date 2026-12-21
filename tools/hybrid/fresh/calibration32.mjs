// Fixed before measurement in docs/hybrid/gf32/protocol.md (e1289d14).
import {rank31} from './synth/rank31.mjs';

export const mean=xs=>xs.length?xs.reduce((a,b)=>a+b,0)/xs.length:null;
const metrics=['width','height','sill'];
function median(xs){
 if(!xs.length||!xs.every(Number.isFinite))throw Error('Missing window dimensions');
 const sorted=xs.toSorted((a,b)=>a-b);
 return mean([sorted[Math.floor((xs.length-1)/2)],sorted[Math.floor(xs.length/2)]]);
}

function describe(windows,run,scale){
 if(!(run>0&&Number.isFinite(run)))throw Error('Invalid perimeter');
 const fields=windows.map(o=>metrics.map((key,i)=>{
  const flags=o.flags??[];
  if(o.rectangular===false||o[key]==null)return null;
  if(i===0?flags.includes('width'):flags.includes('section')||flags.includes('floor'))return null;
  const value=o[key]/scale;
  if(!Number.isFinite(o[key])||value<(i===2?0:.1)||value>10)throw Error('Window units');
  return value;
 }));
 const samples=metrics.map((_,i)=>fields.map(f=>f[i]).filter(x=>x!==null));
 // Supplementary check. Match the width and height of the same window.
 const paired=fields.filter(([w,h])=>w!==null&&h!==null);
 const joint=paired.length?[median(paired.map(([w,h])=>w*h)),median(paired.map(([w,h])=>w/h))]:null;
 return {values:samples.map(median),counts:samples.map(v=>v.length),joint,paired:paired.length,
  run,windows:windows.length,density:10*windows.length/run};
}

export function reference32(doc,floors,run){
 if(doc.train!==false||doc.scope!=='technical_only'||!doc.family||
    doc.unit!=='mm'||doc.z!=='above_local_floor')throw Error('Passport scope or units');
 return {family:doc.family,stratum:doc.stratum,floors,
  ...describe(doc.openings.filter(o=>o.kind==='window'),run,1000)};
}

export function measure32(h){
 const run=h.storeys.reduce((total,{pts})=>total+pts.reduce((sum,[x,y],i)=>{
  const [u,v]=pts[(i+1)%pts.length];
  return sum+Math.hypot(u-x,v-y);
 },0),0);
 const windows=h.walls.flatMap(w=>w.openings).filter(o=>o.kind==='window');
 return describe(windows.map(o=>{
  const level=h.c.level;
  const local=o.b-Math.floor(o.b/level)*level;
  const sill=Math.min(local,level-local)<1e-9?0:local;
  return {width:o.width,height:o.t-o.b,sill};
 }),run,1);
}

const deviations=(row,ref)=>row.values.map((x,i)=>Math.abs(x-ref.values[i]));
function report({rows,missing},target){
 const result={ids:rows.map(r=>r.id),missing,error:null};
 if(missing)return result;
 const errors=metrics.map((_,i)=>mean(rows.map(r=>deviations(r,target)[i])));
 const ranges=metrics.map((_,i)=>{
  const xs=rows.map(r=>r.values[i]);
  return Math.max(...xs)-Math.min(...xs);
 });
 const count=key=>new Set(rows.map(r=>r.project.input[key])).size;
 const jointErrors=target.joint&&rows.every(r=>r.joint)?
  target.joint.map((x,i)=>mean(rows.map(r=>Math.abs(r.joint[i]-x)))):null;
 return {...result,errors,error:mean(errors),ranges,spread:mean(ranges),jointErrors,
  densityError:mean(rows.map(r=>Math.abs(r.density-target.density))),
  score:mean(rows.map(r=>r.original)),roofs:count('roof'),plans:count('plan')};
}

export function compare32(pool,anchor,target){
 if(!anchor.family||!target.family||anchor.family===target.family)throw Error('Related projects');
 const eligible=pool.filter(r=>r.project.input.floors===target.floors)
  .map(r=>({...r,original:r.score}));
 const variant=eligible.map(r=>({...r,score:r.score-mean(deviations(r,anchor))}));
 const base=report(rank31(eligible,'score'),target);
 const selected=report(rank31(variant,'score'),target);
 // Diagnostic only, computed AFTER selection. Never export these candidates.
 const oracle=eligible.map(r=>({...r,score:-mean(deviations(r,target))}));
 const lowerBound=report(rank31(oracle,'score'),target).error;
 return {eligible:eligible.length,base,variant:selected,lowerBound};
}
