import {writeFileSync} from 'node:fs';
import {homes} from './volumes.mjs';
import {diagnose} from './d36_rows.mjs';
import {referenceRows} from './d36_controls.mjs';

let state=36783;
function offset(delta){
 state=(Math.imul(state,1664525)+1013904223)>>>0;
 return (state/2**31-1)*delta/1000;
}
function perturbed(row,mode,delta){
 return row.map(([b,t])=>{
  const db=offset(delta),dt=offset(delta);
  return [b+db,t+(mode==='shared'?db:dt)];
 });
}
const output=['home\tspread\ttruth\tnoise\terror\ttolerance\ttop\tmiddle\tlow\tambiguous\tother'];
function simulate(row,meta,mode,delta){
 const counts=[25,2*delta].map(()=>({top:0,middle:0,low:0,ambiguous:0,other:0}));
 for(let i=0;i<1000;i++){
  const observed=perturbed(row,mode,delta);
  counts[0][diagnose(observed,25).choice]++;
  counts[1][diagnose(observed,2*delta).choice]++;
 }
 counts.forEach((c,j)=>output.push([...meta,mode,delta,j?'bound':'25',...Object.values(c)].join('\t')));
}
function assess(h,spread){
 for(const [key,row] of Object.entries(referenceRows(h,spread))){
  if(key==='equal'&&spread!==60)continue;
  const meta=[h.id,key==='equal'?0:spread,key];
  for(const mode of ['independent','shared'])for(const delta of [0,10,20,25,50,100])
   simulate(row,meta,mode,delta);
 }
}
for(const h of homes.slice(0,5))for(const spread of [60,120,240])assess(h,spread);
writeFileSync('docs/hybrid/d36-false.tsv',output.join('\n')+'\n');
console.log(output.length-1,'cells');
