import assert from 'node:assert/strict';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {root} from './worker.mjs';
import {summary} from './score.mjs';

for(const name of ['fresh','old']){
 const {tasks,stats}=read(root+name+'.json');
 const results=[],seen=new Set();
 const unique=new Set();
 for(const {id,target,methods:m} of tasks){
  const doc=read(root+'rows/'+id+'.json'),audit=read(root+'audit/'+id+'.json');
  const staged=read(root+'staged/'+id+'.json'),r=staged.jobs[target];
  assert.equal(staged.id,id);
  const local=new Set(doc.actions.filter(a=>a.modes.includes('living')&&a.code!==5).map(a=>a.code));
  assert.ok(r.trace.length<=4&&new Set(r.trace.map(v=>v.code)).size===r.trace.length);
  for(const [i,t] of r.trace.entries()){
   const opt=doc.actions.find(a=>a.code===t.code);
   assert.ok(opt.modes.includes('linked')&&!opt.issues.length);
   if(i<2&&local.size)assert.ok(local.has(t.code));
   local.delete(t.code);
   if(staged.extra[t.code])seen.add(id+'/'+t.code);
  }
  const pick=r.pick;
  assert.ok(!pick||r.trace.some(t=>t.code===pick&&!t.reason));
  const [v,flags]=!pick?[doc.base,[]]:staged.extra[pick]??[doc.replies[pick],audit.flags[pick]];
  assert.deepEqual(flags,[]);
  assert.ok(v.ok&&v.flags.every((pass,k)=>pass!==false||doc.base.flags[k]===false));
  const gain=100*(v.lux/doc.base.lux-1);
  assert.ok(Math.abs(r.s-(30*Number(v.garden)+70*Math.max(0,Math.min(1,gain/target))))<1e-6);
  assert.equal(r.a,v.a);
  if(pick)unique.add(id+'/'+pick);
  results.push({id,target,...r,lux:v.lux,delta:r.s-m.priorSafe.s,deltaA:r.a-m.priorSafe.a,
   deltaLiving:r.s-m.livingSafe.s,deltaLinked:r.s-m.linkedSafe.s});
 }
 const totals={...summary(results),wins:results.filter(x=>x.delta>0).length,
  losses:results.filter(x=>x.delta<0).length,lowerA:results.filter(x=>x.deltaA<0).length,
  vsLinked:[results.filter(x=>x.deltaLinked>0).length,results.filter(x=>x.deltaLinked<0).length],
  extra:seen.size,unique:unique.size};
 console.log(name,totals);
 save(root+name+'-final.json',{stats:{...stats,staged:totals},results});
}
