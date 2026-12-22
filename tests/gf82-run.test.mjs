import test from 'node:test';
import assert from 'node:assert/strict';
import {search} from '../tools/hybrid/gf82/run.mjs';
import {applyPatch} from '../tools/hybrid/gf8/gallery/patch.mjs';

const project = {input:{roof:'flat',theme:0,finish:'plain',secondary:'brick'}};
function measure(ctx,p) {
 if (p.input.roof!=='flat') return {ok:false,reason:'applied; outlets'};
 const facts = {wood:p.input.finish==='entry',red:p.input.theme===7,roofChanged:false,
  covered:true,belt:true,contrast:true};
 return {ok:true,reason:'',facts,signals:{living:400,checks:[0,0,0]},hash:JSON.stringify(p)};
}
const ctx = {project,base:measure(null,project)};
const deps = {measure,withBelt:()=>null};
test('Direct, repair, recovery of the original project and side effects',()=>{
 const job=search(ctx,'color',deps);
 assert.equal(job.trials[job.picks.direct].s,50);
 const winner=job.trials[job.picks.customer];
 assert.equal(winner.s,100);
 assert.deepEqual(applyPatch(project,winner.patch).input,
  {...project.input,theme:7,finish:'entry',secondary:'wood'});
 assert.equal(project.input.theme,0);
});
test('Refusals retain every cause, a partial result is never full, software faults escape',()=>{
 const job=search(ctx,'roof',deps);
 assert.equal(job.trials[1].issues.length,2);
 assert.equal(job.trials[1].s,null);
 assert.equal(job.trials[job.picks.customer].s,50);
 assert.equal(job.picks.direct,0);
 assert.throws(()=>search(ctx,'roof',{...deps,measure:()=>{throw new TypeError('fault')}}),/fault/);
});
