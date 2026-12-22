import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {verifyChoice} from '../gf815/audit.mjs';
import {optimum} from '../gf816/limits.mjs';
import {gallery} from '../gf817/audit.mjs';
import {dir,confirmHomes} from '../gf817/confirm.mjs';
import {root,holdout} from './scan.mjs';

export function verifyTrace(doc,target,start,run){
 const n=start.trace.length;
 assert.deepEqual(run.trace.slice(0,n),start.trace);
 assert(run.trace.length<=4);
 const used=new Set(run.trace.map(t=>t.code));
 assert.equal(used.size,run.trace.length);
 let best=start;
 const lookup=code=>doc.actions.find(a=>a.code===code);
 const size=code=>lookup(code).x.delta+lookup(code).x.shift;
 for(const {code,reason} of run.trace.slice(n)){
  assert.equal(best.s,100);
  assert(best.a<100&&!doc.reasons[code]);
  const r=lookup(code).result;
  assert.equal(reason,r.reason??'');
  if(!r.ok||!r.garden||100*(r.lux/doc.base.lux-1)<target-1e-8)continue;
  if(r.a>best.a||r.a===best.a&&size(code)<size(best.pick))best={pick:code,a:r.a,s:100};
 }
 for(const key of ['pick','s','a'])assert.equal(run[key],best[key]);
 assert.equal(run.new??0,0);
}

function audit(item,jobs,folder){
 const doc=read(folder+'rows/'+item.id+'.json');
 assert.equal(doc.key,item.key);
 assert.equal(doc.id,item.id);
 assert.deepEqual(jobs.map(j=>j.target),[5,10,15]);
 const codes=new Set();
 const actions=doc.actions.filter(x=>!doc.reasons[x.code]);
 for(const {target,methods,available} of jobs){
  const {stop,ceiling}=methods;
  verifyChoice({...doc,actions},target,stop);
  const best=optimum(doc,target,doc.actions.length);
  for(const key of ['pick','s','a'])assert.equal(ceiling[key],best[key]);
  const unused=actions.filter(a=>!stop.trace.some(t=>t.code===a.code));
  assert.deepEqual(available,stop.s<100||stop.trace.length===4?[]:unused.filter(a=>
   a.result.ok&&a.result.a>stop.a&&a.result.garden&&a.result.lux/doc.base.lux>=1+target/100-1e-10
  ).map(a=>a.code));
  assert.equal(Object.keys(methods).length,7);
  for(const [name,r] of Object.entries(methods)){
   if(name!=='ceiling')verifyTrace(doc,target,stop,r);
   if(r.pick)codes.add(r.pick);
  }
 }
 const frames=gallery(item,doc,codes);
 save(root+'images/'+item.id+'.json',{...frames,codes:[...codes]});
 console.log(item.id,codes.size);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part=0,total=1]=process.argv.slice(2).map(Number);
 mkdirSync(root+'images',{recursive:true});
 for(const [folder,panel,name] of [[root,holdout(),'test'],[dir,confirmHomes(),'diagnosis']]){
  const {jobs}=read(root+name+'.json');
  assert.equal(jobs.length,72);
  for(const [i,item] of panel.entries())if(i%total===part)
   audit(item,jobs.filter(j=>j.id===item.id),folder);
 }
}
