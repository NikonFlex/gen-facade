import {generate} from './core.mjs';
import assert from 'node:assert/strict';
import {loadCases,sum,near} from './audit-cases.mjs';

function check(h,a){
 assert.deepEqual(h.walls,a.walls);
 assert.deepEqual(h.brief.roles,a.brief.roles);
 assert.deepEqual(h.c.rooms,a.c.rooms);
 assert.equal(h.metrics.glassArea,a.metrics.glassArea);
 assert.equal(h.metrics.windowArea,a.metrics.windowArea);
 const f=h.metrics.finishes;
 near(f.area,f.exposed+sum(f.walls,w=>w.visible.trim));
 for(const w of f.walls){
  const frames=h.metrics.details[w.wall].items;
  for(const [i,d] of frames.entries()){
   assert.deepEqual(d.cells,a.metrics.details[w.wall].items[i].cells);
   const b=w.visible.borders[i];
   near(2*(d.outer.t-d.outer.b)+(d.kind==='window'?2:1)*d.outer.width,b.main+sum(b.parts,x=>x));
  }
 }
 return f.area-f.exposed;
}
const {lib,sample,experiment}=loadCases();
function series(set,split,look,scope){
 const casingFit=scope==='strict'?null:{scope};
 const {values:out,reasons}=experiment(set,{...look,casingFit},(h,a)=>{
   const trim=check(h,a),fit=h.metrics.casingFit;
   assert.equal(h.c.theme,look.theme);
   assert.equal(h.c.finish,look.finish);
   const items=h.metrics.details.flatMap(w=>w.items.filter(d=>d.kind==='window'));
   const changed=items.filter(d=>(d.casing??look.casing)!==look.casing).length;
   assert.equal(changed,fit?.changed??0);
   return {trim,changed,windows:items.length};
 });
 const row=[split,look.theme,look.finish,look.casing,scope,set.length,out.length,out.filter(x=>x.changed).length,
  sum(out,x=>x.windows),sum(out,x=>x.changed),sum(out,x=>x.trim).toFixed(5),reasons];
 console.log(row.join('\t'));
}
console.log('split theme finish casing scope total passed adapted windows changed trim_m2 reasons'.split(' ').join('\t'));
for(const split of ['standard','court','cover','rooms']){
 let set;
 if(['standard','court'].includes(split)){
  set=sample(split);
 }else{
  const c=split==='cover'?lib.trimExample:{...lib.trimExample,rooms:[{wall:0,floor:1,from:0,to:12,use:'living',head:2.55}]};
  set=Object.keys(lib.plans).flatMap(plan=>Array.from({length:6},(_,seed)=>generate(lib,{...c,plan,seed})));
 }
 for(const look of [{theme:10,finish:'base',casing:'crown'},{theme:15,finish:'entry',casing:'board'},{theme:6,finish:'plain',casing:'plain'}])
  for(const scope of ['strict','house','wall','floor','window'])series(set,split,look,scope);
}
