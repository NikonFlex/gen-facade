import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {verifyChoice} from '../gf815/audit.mjs';
import {homes,root} from './control.mjs';
import {gallery} from './audit.mjs';

const {jobs}=read(root+'screened.json'),split=read(root+'split.json');
const masks=read(root+'trim.json').data;
assert.equal(jobs.length,144);
assert.equal(split.jobs.length,144);
assert.equal(masks.length,48);
mkdirSync(root+'followup',{recursive:true});
let total=0;
for(const item of homes('test')){
 const {id}=item;
 const doc=read(root+'test/'+id+'.json');
 const audit=read(root+'audit/'+id+'.json');
 const codes=new Set(),mask=masks.find(m=>m.id===id).reasons;
 const batch=jobs.filter(j=>j.id===id);
 assert.deepEqual(batch.map(j=>j.target),[5,10,15]);
 for(const {target,methods} of batch){
  const divided=split.jobs.find(j=>j.id===id&&j.target===target);
  assert.equal(Object.keys(methods).length,4);
  for(const [k,r] of Object.entries({...methods,split:divided.run})){
   const choices=k.startsWith('prior_')?doc.actions.slice(0,doc.priorCount):doc.actions;
   const actions=k==='split'?choices:choices.filter(a=>!mask[a.code]);
   verifyChoice({...doc,actions},target,r);
   if(r.pick&&!audit.codes.includes(r.pick))codes.add(r.pick);
  }
 }
 const frames=codes.size?gallery(item,doc,codes):null;
 if(frames)save(root+'followup/'+id+'.json',frames);
 total+=codes.size;
}
console.log('Additional replayed projects',total);
