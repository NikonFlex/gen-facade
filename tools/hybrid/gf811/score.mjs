import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {sample} from '../gf810/run.mjs';
import {root,fresh} from './worker.mjs';

export function fallback(doc,run,target,flags){
 const base=doc.base;
 let best={pick:0,s:30*Number(base.garden),a:base.a,edit:0,outside:[]};
 for(const {code,reason} of run.trace){
  if(reason)continue;
  const option=doc.actions.find(v=>v.code===code),r=doc.replies[code];
  assert.ok(r.ok&&Array.isArray(flags[code]));
  if(flags[code].length||option.issues.length)continue;
  const gain=100*(r.lux/base.lux-1);
  const s=+(30*Number(r.garden)+70*Math.max(0,Math.min(1,gain/target))).toFixed(7);
  const a=r.a,edit=option.x.shift+option.x.delta;
  if(s>best.s||s===best.s&&(a>best.a||a===best.a&&edit<best.edit))
   best={s,a,edit,pick:code,outside:option.outside};
 }
 return best;
}

export function summary(rows){
 const sum=f=>rows.reduce((n,r)=>n+Number(f(r)),0);
 return {n:rows.length,full:sum(r=>r.s===100),s:sum(r=>r.s)/rows.length,a:sum(r=>r.a)/rows.length,
  other:sum(r=>r.outside.length>0),review:sum(r=>!!r.pending),decor:sum(r=>!!r.decor?.length),
  calls:sum(r=>r.trace?.length??0),refused:sum(r=>r.trace?.filter(t=>t.reason).length??0)};
}

function aggregate(items){
 const tasks=[],reasons={};
 let replayed=0;
 for(const {id} of items){
  const doc=read(root+'rows/'+id+'.json'),audit=read(root+'audit/'+id+'.json');
  assert.equal(doc.id,audit.id);
  replayed+=audit.replayed.length;
  for(const {target,runs} of doc.jobs){
   const methods={};
   for(const [name,r] of Object.entries(runs)){
    const decor=r.pick?audit.flags[r.pick]:[];
    methods[name]={...r,decor};
    const safe=fallback(doc,r,target,audit.flags);
    methods[name+'Safe']=safe;
    if(!r.pending&&!decor.length)assert.equal(safe.pick,r.pick);
    if(name==='linked')for(const v of r.trace)if(v.reason)reasons[v.reason]=(reasons[v.reason]??0)+1;
   }
   tasks.push({id,target,methods});
  }
 }
 const stats={};
 for(const key of Object.keys(tasks[0].methods)){
  const rows=tasks.map(t=>t.methods[key]);
  const first=tasks.map(t=>t.methods[key.endsWith('Safe')?'priorSafe':'prior']);
  stats[key]={...summary(rows),wins:rows.filter((v,i)=>v.s>first[i].s).length,
   losses:rows.filter((v,i)=>v.s<first[i].s).length,
   lowerA:rows.filter((v,i)=>v.a<first[i].a).length};
 }
 return {stats,tasks,replayed,reasons};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 for(const [group,items] of [['fresh',fresh()],['old',sample()]]){
  const results=aggregate(items);
  save(root+group+'.json',results);
  console.log(group,items.length,results.replayed);
  for(const [mode,v] of Object.entries(results.stats))
   console.log(mode,v.full,v.s.toFixed(2),v.a.toFixed(2),v.other,v.decor,v.review,v.wins,v.losses,v.lowerA);
 }
}
