import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {generate} from './synth/core.mjs';
import {verifyPlan} from './plan23.mjs';

const [lib,old,next]=process.argv.slice(2).map(p=>JSON.parse(readFileSync(p)));
const byId=new Map(old.cards.map(c=>[c.id,c]));
assert.equal(byId.size,480);
assert.equal(next.cards.length,byId.size);
function stats(h,r){
 const v={windows:0,upper:0,matched:0,canopy:+h.c.canopy,decor:0};
 for(const w of h.walls){
  const row=w.openings.filter(o=>o.kind==='window');
  const low=row.filter(o=>o.b<h.c.level),upper=row.filter(o=>o.b>=h.c.level);
  const hits=upper.filter(o=>low.some(p=>Math.abs(p.u-o.u)<=.01)).length;
  const view=r.views[w.index];
  assert.deepEqual([row.length,upper.length,hits],[view.count,view.upper,view.aligned]);
  v.windows+=row.length;v.upper+=upper.length;v.matched+=hits;
 }
 const ids=[...new Set(h.decor.log.filter(t=>t.status==='applied').map(t=>t.id))];
 assert.deepEqual(ids,r.applied);
 v.decor=ids.filter(i=>i<149).length;
 return v;
}
function total(records){
 return Object.fromEntries(Object.keys(records[0]).map(k=>[k,records.reduce((s,r)=>s+r[k],0)]));
}
function control(card,h){
 const {keep,...rest}=card.input;
 const plain=keep?generate(lib,rest):h;
 const axes=plain.composition.walls.flatMap(w=>w.levels[1]?.axes??[]);
 for(const w of plain.walls){
  const final=h.walls[w.index].openings;
  assert.equal(w.openings.length,final.length);
  w.openings.forEach((o,j)=>{
   const p=final[j];
   assert.deepEqual(o.kind==='window'&&o.b>=plain.c.level?{...o,u:p.u}:o,p);
  });
 }
 return axes.filter(a=>a.matched).length;
}
function compare(card){
 const prior=byId.get(card.id);
 byId.delete(card.id);
 const a=generate(lib,prior.input),b=generate(lib,card.input);
 verifyPlan(a,b,card.locked);
 assert.deepEqual([card.style,card.locked],[prior.style,prior.locked]);
 assert(!card.applied.some(i=>i>=149||[114,115].includes(i)));
 if(prior.reason)assert(b.c.canopy&&!b.balcony);
 const before=stats(a,prior),after=stats(b,card);
 return {before,after,control:control(card,b),locked:card.locked,shift:after.matched-before.matched,
  fewer:after.windows<before.windows,shape:a.c.roof!==b.c.roof||a.c.fold!==b.c.fold,
  rise:a.c.rise!==b.c.rise,landing:a.c.deck!==b.c.deck};
}
const results=next.cards.map(compare);
assert.equal(byId.size,0);
for(const locked of [false,true]){
 const rows=results.filter(r=>r.locked===locked);
 assert.equal(rows.length,240);
 const count=fn=>rows.filter(fn).length;
 console.log(JSON.stringify({locked,before:total(rows.map(r=>r.before)),after:total(rows.map(r=>r.after)),
  withoutAlignment:rows.reduce((s,r)=>s+r.control,0),moreAxes:count(r=>r.shift>0),lessAxes:count(r=>r.shift<0),fewerWindows:count(r=>r.fewer),
  shape:count(r=>r.shape),rise:count(r=>r.rise),landing:count(r=>r.landing)}));
}
