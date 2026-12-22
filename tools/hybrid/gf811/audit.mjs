import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {generate} from '../fresh/synth/core.mjs';
import {createContext} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {lib,evaluate,read} from '../gf88/scan.mjs';
import {coordinates} from '../gf89/detail.mjs';
import {screen} from '../gf810/menu.mjs';
import {sample} from '../gf810/run.mjs';
import {otherRooms,menu} from './menu.mjs';
import {decorFlags} from './decor.mjs';
import {fresh,root} from './worker.mjs';

const [group,part=0,total=1]=process.argv.slice(2);
const replay=group==='fresh';
assert.ok(replay||group==='old');
mkdirSync(root+'audit',{recursive:true});
for(const [i,item] of (replay?fresh():sample()).entries()){
 if(i%Number(total)!==Number(part))continue;
 const {id,house,project}=item;
 const doc=read(root+'rows/'+id+'.json');
 assert.equal(doc.id,id);
 const {options}=menu(item);
 const h=generate(lib,structuredClone(project.input));
 const ctx=replay?createContext(lib,house):null;
 if(replay)assert.deepEqual(evaluate(ctx,project),doc.base);
 const flags={},verified=new Set();
 assert.deepEqual(doc.jobs.map(v=>v.target),[5,10,15]);
 for(const job of doc.jobs){
  assert.deepEqual(Object.keys(job.runs),['prior','living','linked','review']);
  for(const [mode,run] of Object.entries(job.runs)){
   assert.equal(run.trace.length,Math.min(4,[...options.values()].filter(x=>x.modes.includes(mode)).length));
   assert.equal(new Set(run.trace.map(v=>v.code)).size,run.trace.length);
   for(const {code,reason} of run.trace){
    const opt=options.get(code);
    assert.ok(opt.modes.includes(mode));
    if(reason)continue;
    const r=doc.replies[code];
    assert.ok(r.ok&&r.flags.every((pass,k)=>pass!==false||doc.base.flags[k]===false));
    if(Object.hasOwn(flags,code))continue;
    const after=generate(lib,structuredClone(opt.project.input));
    assert.deepEqual(coordinates({input:{fixed:after.walls.map(w=>w.openings)}}),opt.x.coords);
    assert.deepEqual(screen(h,{input:{fixed:after.walls.map(w=>w.openings)}}),opt.issues);
    flags[code]=decorFlags(h,after);
   }
   const code=run.pick;
   assert.ok(!code||run.trace.some(v=>v.code===code&&!v.reason));
   const opt=options.get(code);
   if(mode!=='review')assert.ok(!run.pending&&!opt?.issues.length);
   assert.equal(run.pending,Boolean(opt?.issues.length));
   assert.deepEqual(run.outside,code?otherRooms(project,opt.project):[]);
   if(mode==='living')assert.equal(run.outside.length,0);
   const answer=code?doc.replies[code]:doc.base;
   assert.equal(run.a,answer.a);
   const gain=100*(answer.lux/doc.base.lux-1);
   assert.ok(Math.abs(run.s-(30*Number(answer.garden)+70*Math.max(0,Math.min(1,gain/job.target))))<1e-6);
   if(replay&&code&&!verified.has(code)){
    assert.deepEqual(evaluate(ctx,opt.project),answer);
    verified.add(code);
   }
  }
 }
 save(root+'audit/'+id+'.json',{id,flags,replayed:[...verified]});
 console.log(id,verified.size);
}
