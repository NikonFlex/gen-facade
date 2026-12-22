import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {verifyChoice} from '../gf815/audit.mjs';
import {optimum} from '../gf816/limits.mjs';
import {gallery} from './audit.mjs';
import {confirmHomes,dir} from './confirm.mjs';

const {jobs}=read(dir+'report.json');
const [part=0,total=1]=process.argv.slice(2);
assert.equal(jobs.length,72);
mkdirSync(dir+'verified',{recursive:true});
for(const [i,item] of confirmHomes().entries()){
 if(i%+total!==+part)continue;
 const doc=read(dir+'rows/'+item.id+'.json');
 assert.equal(doc.key,item.key);
 const codes=new Set();
 const batch=jobs.filter(j=>j.id===item.id);
 assert.deepEqual(batch.map(j=>j.target),[5,10,15]);
 for(const j of batch){
  assert.equal(Object.keys(j.methods).length,6);
  for(const [name,r] of Object.entries(j.methods)){
   const src=name.startsWith('prior_')?doc.actions.slice(0,doc.priorCount):doc.actions;
   const actions=src.filter(a=>!doc.reasons[a.code]);
   if(name.endsWith('_ceiling')){
    const result=optimum({...doc,actions},j.target,actions.length);
    for(const k of ['pick','s','a'])assert.equal(r[k],result[k]);
   }else verifyChoice({...doc,actions},j.target,r);
   if(r.pick)codes.add(r.pick);
  }
 }
 const frames=gallery(item,doc,codes);
 save(dir+'verified/'+item.id+'.json',{id:item.id,codes:[...codes],...frames});
 console.log(item.id,codes.size);
}
