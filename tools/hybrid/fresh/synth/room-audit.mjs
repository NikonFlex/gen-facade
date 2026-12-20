import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {geometryOnly} from './core.mjs';

const lib=JSON.parse(readFileSync(new URL('./library.json',import.meta.url)));
// Control: if every ratio is within tolerance, the original weighted score decides.
if(process.argv[3]==='weighted')lib.layout.roomTolerance=1;
const mean=xs=>(xs.reduce((s,x)=>s+x,0)/xs.length).toFixed(4);
function probe(plan,profile,seed,target){
 const input=structuredClone(lib.roomExample);
 Object.assign(input,{seed,profile,grid:process.argv[2]??lib.defaults.grid});
 if(plan==='skew')input.points=[[0,0],[1,0],[.75,1],[0,1]];else input.plan=plan;
 delete input.rooms[0].glassTarget;
 const before=geometryOnly(lib,input).metrics.rooms[0].glassToFloor;
 input.rooms[0].glassTarget=target;
 const h=geometryOnly(lib,input);
 const fixed=h.walls.map(w=>w.openings);
 const copy=geometryOnly(lib,{...input,fixed});
 assert.deepEqual(copy.walls,h.walls);
 assert.deepEqual(copy.metrics.rooms,h.metrics.rooms);
 const candidates=h.choice.candidates.filter(v=>!v.rejection);
 const raw=candidates.filter(v=>!v.fitted).sort((a,b)=>a.score-b.score)[0];
 const after=h.metrics.rooms[0];
 assert.ok(after.crossWallSpan>.94);
 return {baseline:Math.abs(before-target),ranked:raw.loss.rooms,chosen:after.error,
  within:after.error<=.01,available:candidates.some(v=>v.loss.rooms<=.01),ratio:after.glassToFloor};
}
console.log('plan\ttarget\tn\tbaseline_mae\tranked_mae\tchosen_mae\twithin_1pp\tavailable_1pp\tmean_ratio');
for(const plan of [...Object.keys(lib.plans),'skew'])for(const target of [.12,.30,.02]){
 const results=[];
 for(const profile of Object.keys(lib.profiles))for(let seed=0;seed<8;seed++){
  results.push(probe(plan,profile,seed,target));
 }
 const errors=['baseline','ranked','chosen'].map(k=>mean(results.map(r=>r[k])));
 console.log([plan,target,results.length,...errors,results.filter(v=>v.within).length,
  results.filter(v=>v.available).length,mean(results.map(v=>v.ratio))].join('\t'));
}
