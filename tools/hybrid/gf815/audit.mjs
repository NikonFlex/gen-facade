import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {items,prepare,root} from './scan.mjs';

function value(base,r,target){
 const gain=100*(r.lux/base.lux-1);
 return {s:+(30*Number(r.garden)+70*Math.max(0,Math.min(1,gain/target))).toFixed(7),a:r.a};
}

export function verifyChoice(doc,target,run){
 const codes=run.trace.map(t=>t.code);
 assert.ok(codes.length<=4&&new Set(codes).size===codes.length);
 let best={pick:0,...value(doc.base,doc.base,target),edit:0};
 for(const step of run.trace){
  assert.ok(best.s<100);
  const a=doc.actions.find(a=>a.code===step.code);
  const reason=step.vision?.veto?'визуальная проверка':a.result.reason??'';
  assert.equal(step.reason,reason);
  if(reason)continue;
  assert.ok(a.result.ok);
  const {s,a:quality}=value(doc.base,a.result,target);
  const edit=a.x.delta+a.x.shift;
  if(s>best.s||s===best.s&&(quality>best.a||quality===best.a&&edit<best.edit))
   best={s,a:quality,pick:a.code,edit};
 }
 assert.ok(best.s===100||codes.length===Math.min(4,doc.actions.length));
 assert.equal(run.pick,best.pick);
 assert.ok(Math.abs(run.s-best.s)<1e-6&&run.a===best.a);
}

function audit(item,jobs){
 const doc=read(root+'test/'+item.id+'.json');
 const {actions,check,base}=prepare(item);
 assert.deepEqual(doc.base,base);
 assert.equal(doc.key,item.key);
 assert.deepEqual(actions.map(({project,...rest})=>rest),doc.actions.map(({result,...rest})=>rest));
 assert.deepEqual(jobs.map(j=>j.target),[5,10,15]);
 const codes=new Set();
 for(const {target,methods} of jobs)for(const [method,run] of Object.entries(methods)){
  if(method!=='ceiling')verifyChoice(doc,target,run);
  if(run.pick)codes.add(run.pick);
 }
 for(const code of codes){
  const result=check(actions.find(a=>a.code===code));
  assert.equal(result.ok,true);
  assert.deepEqual(result,doc.actions.find(a=>a.code===code).result);
 }
 return {id:item.id,base:base.hash,verified:[...codes]};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part=0,total=1]=process.argv.slice(2);
 const jobs=read(root+'jobs.json');
 const houses=items('test');
 assert.equal(jobs.length,houses.length*3);
 mkdirSync(root+'audit',{recursive:true});
 for(const [i,item] of houses.entries()){
  if(i%Number(total)!==Number(part))continue;
  const result=audit(item,jobs.filter(j=>j.id===item.id));
  save(root+'audit/'+item.id+'.json',result);
  console.log(item.id,result.verified.length);
 }
}
