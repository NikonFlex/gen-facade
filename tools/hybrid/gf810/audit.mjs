import assert from 'node:assert/strict';
import {generate} from '../fresh/synth/core.mjs';
import {createContext} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {lib,evaluate,read} from '../gf88/scan.mjs';
import {extended,screen} from './menu.mjs';
import {root,sample} from './run.mjs';

const tasks=read(root+'decisions.json');
assert.equal(tasks.length,447);
const summary={checked:0,live:0,oldIssues:{},candidates:{}};
const count=(obj,key)=>obj[key]=(obj[key]??0)+1;
for(const item of sample()){
 const {project,id,house}=item;
 const doc=read(root+'rows/'+id+'.json'),bank=read(root+'menu/'+id+'.json');
 const menu=extended(item,doc),h=generate(lib,structuredClone(project.input));
 const seen=new Set();
 const runs=tasks.filter(d=>d.id===id);
 assert.deepEqual(runs.map(d=>d.target),[5,10,15]);
 let ctx;
 for(const d of runs){
  for(const name of new Set(d.previous.violations.map(v=>v.rule)))count(summary.oldIssues,name);
  for(const key of ['before','extended']){
   const {pick,trace,s,a}=d[key];
   assert.ok(trace.length<=4&&new Set(trace.map(t=>t.code)).size===trace.length);
   if(pick)assert.ok(trace.some(t=>t.code===pick&&!t.reason));
   const result=pick?bank.actions.find(v=>v.code===pick).result:bank.base;
   assert.ok(result.ok&&result.flags.every((pass,i)=>pass!==false||bank.base.flags[i]===false));
   assert.equal(a,result.a);
   const gain=100*(result.lux/bank.base.lux-1);
   assert.ok(Math.abs(s-(30*Number(result.garden)+70*Math.max(0,Math.min(1,gain/d.target))))<1e-6);
   const p=pick?menu.get(pick):project;
   assert.deepEqual(screen(h,p),[]);
   summary.checked++;
   if(pick>=100&&!seen.has(pick)){
    ctx??=createContext(lib,house);
    const rerun=evaluate(ctx,p);
    assert.deepEqual(rerun,result);
    const materialized=generate(lib,structuredClone(p.input));
    assert.deepEqual(screen(h,{input:{fixed:materialized.walls.map(w=>w.openings)}}),[]);
    seen.add(pick);
    summary.live++;
   }
  }
 }
 for(const v of doc.more){
  const stats=summary.candidates[v.kind]??={tested:0,engine:0,composition:0,both:0};
  stats.tested++;
  stats.engine+=Number(v.result.ok);
  stats.composition+=Number(!v.issues.length);
  stats.both+=Number(v.result.ok&&!v.issues.length);
 }
}
console.log(summary);
save(root+'audit.json',summary);
