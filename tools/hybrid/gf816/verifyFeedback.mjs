import assert from 'node:assert/strict';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {items} from '../gf815/scan.mjs';
import {verify} from './audit.mjs';
import {build,root,fresh} from './scan.mjs';

const report=[];
for(const split of ['test','diagnosis']){
 const {jobs}=read(root+split+'-feedback.json');
 assert.equal(jobs.length,144);
 for(const item of split==='test'?fresh():items('test')){
  const doc=read(root+split+'/'+item.id+'.json');
  const batch=jobs.filter(j=>j.id===item.id);
  assert.deepEqual(batch.map(j=>j.target),[5,10,15]);
  const codes=new Set();
  for(const {methods,target} of batch){
   verify(doc,target,'graph',methods.graph);
   verify(doc,target,'graph',methods.retry);
   if(methods.retry.pick!==methods.graph.pick&&methods.retry.pick)codes.add(methods.retry.pick);
  }
  if(!codes.size)continue;
  const {options,check}=build(item);
  for(const code of codes){
   const answer=check(options.find(a=>a.code===code));
   assert(answer.ok);
   assert.deepEqual(answer,doc.actions.find(a=>a.code===code).result);
  }
  report.push({id:item.id,codes:[...codes]});
 }
}
save(root+'feedback-audit.json',report);
console.log(report);
