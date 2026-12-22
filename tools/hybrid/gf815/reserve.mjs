import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {root,items,prepare} from './scan.mjs';
import {verifyChoice} from './audit.mjs';

// Decide on the prefix only, even when the discarded fourth action would have succeeded.
export function reserve(run,base,garden){
 if(base.garden||run.trace.length!==4)return run;
 const prefix=run.trace.slice(0,3);
 if(prefix.some(t=>!t.reason||t.code===5))return run;
 assert.equal(garden.code,5);
 const r=garden.result;
 assert.ok(r.ok&&r.garden&&r.lux===base.lux);
 return {pick:5,s:30,a:r.a,new:0,outside:[],trace:[...prefix,{code:5,reason:''}]};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const jobs=read(root+'jobs.json'),replayed=[];
 const houses=items('test');
 for(const item of houses){
  const doc=read(root+'test/'+item.id+'.json');
  const garden=doc.actions.find(a=>a.code===5);
  let replacement=false;
  for(const job of jobs.filter(j=>j.id===item.id))for(const [method,r] of Object.entries(job.methods)){
   if(!r.trace)continue;
   const next=reserve(r,doc.base,garden);
   verifyChoice(doc,job.target,next);
   if(next!==r&&r.trace[3].code!==5)replacement=true;
   job.methods[method]=next;
  }
  if(replacement){
   const {actions,check}=prepare(item);
   assert.deepEqual(check(actions.find(a=>a.code===5)),garden.result);
   replayed.push(item.id);
  }
 }
 save(root+'reserve.json',{replayed,jobs});
}
