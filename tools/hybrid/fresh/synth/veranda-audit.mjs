import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {geometryOnly} from './core.mjs';
import {basis} from './decks.mjs';
const lib=JSON.parse(readFileSync(new URL('./library.json',import.meta.url)));
const demo=lib.verandaExample,plan=lib.plans.court.points;
const fixed=h=>h.walls.map(w=>w.openings);
const cases={
 court:plan,
 unequal:plan.map(([x,y],i)=>[x,(i===6||i===7) ? .94 : y]),
 skew:plan.map(([x,y],i)=>[i===3||i===6?x+.04:x,y])
};
console.log('plan\tfloor\tgrade\tcover\tpassages\tlength\twidth\twith\twithout\tinside');
for(const [name,points] of Object.entries(cases))for(const floor of [1,2])for(const grade of [0,8])for(const cover of [false,true]){
 const rooms=demo.rooms.map(z=>({...z,floor,to:z.wall===5&&name==='unequal'?4.8:z.to}));
 const decks=[{...demo.decks[0],floor,cover,u:name==='unequal'?2.4:2.1}];
 const cfg={...demo,rooms,decks,grade,points};
 const a=geometryOnly(lib,cfg);
 for(const [key,passages] of Object.entries({unknown:null,bridge:[],loop:demo.passages,direct:[['Зал','Кухня']]})){
  const h=geometryOnly(lib,{...cfg,passages,fixed:fixed(a)});
  assert.deepEqual(fixed(a),fixed(h));
  const [r]=h.metrics.links,d=h.decks[1];
  const p=basis(h.walls[d.wall]).point(d.u,d.projection),q=basis(h.walls[d.across]).point(d.otherU,0);
  assert.ok(Math.hypot(p[0]-q[0],p[1]-q[1])<1e-8);
  assert.equal(r.known,passages!==null);
  assert.equal(r.without,passages?.length||null);
  assert.equal(r.withDeck,1);
  console.log([name,floor,grade,+cover,key,d.projection.toFixed(5),d.span,r.withDeck,r.without??'-',r.inside??'-'].join('\t'));
 }
}
