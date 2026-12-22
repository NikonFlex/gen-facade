import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {verifyChoice} from '../gf815/audit.mjs';
import {reconstruct} from './frames.mjs';
import {optimum} from './limits.mjs';
import {build,fresh,root} from './scan.mjs';

const modes=['geometry','frozen','graph','no_edges','old','old_geometry','exhaustive','ceiling'];
export function verify(row,target,mode,r){
 const n=['old','old_geometry','exhaustive'].includes(mode)?row.oldCount:row.actions.length;
 if(mode==='ceiling'||mode==='exhaustive'){
  const best=optimum(row,target,n);
  assert(!r.trace);
  for(const key of ['pick','s','a'])assert.equal(r[key],best[key]);
 }else{
  assert(r.trace.every(t=>!t.vision));
  verifyChoice({...row,actions:row.actions.slice(0,n)},target,r);
 }
}

// JSON writes -0 cm as 0 cm. Preserve all non-zero displacements exactly.
export function previewForAudit({project,x,...rest}){
 assert(Number.isFinite(x.down));
 return {...rest,x:{...x,down:x.down===0?0:x.down}};
}

export function audit(item,jobs){
 const doc=read(root+'test/'+item.id+'.json');
 const {options,base,check,actions}=build(item);
 assert.equal(doc.key,item.key);
 assert.equal(doc.id,item.id);
 assert.deepEqual(doc.base,base);
 assert.equal(doc.oldCount,actions.length);
 assert.deepEqual(options.map(previewForAudit),doc.actions.map(({result,...o})=>o));
 assert.deepEqual(jobs.map(j=>j.target),[5,10,15]);
 const codes=new Set();
 for(const j of jobs){
  assert.deepEqual(Object.keys(j.methods).sort(),[...modes].sort());
  for(const [mode,run] of Object.entries(j.methods)){
   verify(doc,j.target,mode,run);
   if(run.pick)codes.add(run.pick);
  }
 }
 for(const code of codes){
  const option=options.find(a=>a.code===code);
  assert.deepEqual(reconstruct(item.project,option),option.project);
  const recomputed=check(option);
  assert.equal(recomputed.ok,true);
  assert.deepEqual(recomputed,doc.actions.find(a=>a.code===code).result);
 }
 return {id:item.id,codes:[...codes],hash:base.hash};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part=0,total=1]=process.argv.slice(2);
 const jobs=read(root+'jobs.json'),homes=fresh();
 assert.equal(jobs.length,144);
 assert.equal(homes.length,48);
 mkdirSync(root+'audit',{recursive:true});
 for(const [i,h] of homes.entries()){
  if(i%+total!==+part)continue;
  const row=audit(h,jobs.filter(j=>j.id===h.id));
  save(root+'audit/'+h.id+'.json',row);
  console.log(h.id,row.codes.length);
 }
}
