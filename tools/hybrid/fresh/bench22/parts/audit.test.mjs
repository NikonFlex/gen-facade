import {test} from 'node:test';
import assert from 'node:assert/strict';
import {inventory, check, assemblies, capFits, serialize} from './audit.mjs';

test('183 IDs and distinct layers of evidence',()=>{
 const rows=inventory();
 assert.equal(rows.length,183);
 assert.deepEqual(rows.filter(r=>r.basis==='analogy').map(r=>r.id),[12,15,84,104,143,144,146]);
 const byId=id=>rows[id-1];
 assert.equal(byId(114).direct,'15,17');
 assert.equal(byId(114).profiles,'15,17,20,24');
 assert.equal(byId(115).profiles,'-');
 assert.equal(byId(45).profiles,'-');
 assert.equal(byId(39).name,'Треугольные сандрики');
 assert.equal(serialize(rows).split('\n').length,185);
});
test('Reject lost, duplicated, mislabelled or falsely attributed rows',()=>{
 const rows=inventory();
 assert.throws(()=>check(rows.slice(1)));
 assert.throws(()=>check(rows.concat(rows[120])));
 for(const bad of [{id:1},{name:'Ставни'},{direct:'2'},{related:'184'},{related:'-'},{placement:''}]){
  const copy=structuredClone(rows);
  Object.assign(copy[114],bad);
  assert.throws(()=>check(copy));
 }
});
test('A matching ID on a different wall must not complete a set',()=>{
 const a=(id,wall,status='applied')=>({id,wall,status});
 const log=[a(114,0),a(115,0),a(115,1),a(114,1,'skip'),a(116,2),a(117,2),a(118,2),a(119,2)];
 assert.deepEqual(assemblies(log,[114,115]),{complete:[0],partial:[1]});
 assert.deepEqual(assemblies(log,[109,111,116,117,118,119]),{complete:[],partial:[2]});
});
test('Cap has to touch and be centred on a single shaft',()=>{
 const box=(id,y,z)=>({id,wall:0,points:[[3,y],[4,y],[4,y+1],[3,y+1]],z,depth:.39});
 const parts=[box(114,1,.39),box(115,2,.38)];
 assert(capFits(parts,0));
 for(const shift of [p=>p[1].points.forEach(v=>v[0]+=.001),p=>p[1].points.forEach(v=>v[1]+=.001),
  p=>p[1].wall=1,p=>p[1].z=.9,p=>p.push(box(114,1,.39))]){
  const altered=structuredClone(parts);
  shift(altered);
  assert(!capFits(altered,0));
 }
});
