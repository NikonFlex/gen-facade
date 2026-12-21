import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const base={plan:'bar',profile:'wide',grade:0,deck:'none',casing:'plain',floors:1};
const house=(id,c={})=>geometryOnly(lib,{...base,decor:{required:[id]},...c});
test('2.1 · ниша имеет задник и четыре откоса за плоскостью стены',()=>{
 const h=house(21),niches=h.decor.parts.filter(p=>p.cut);
 assert.ok(niches.length);
 for(const p of niches){
  assert.ok(p.z<0&&p.z>=-h.r.thickness);
  assert.equal(h.decor.parts.filter(q=>q.wall===p.wall).length,5);
  assert.ok(h.decor.parts.filter(q=>q.wall===p.wall).every(q=>q.z+q.depth<=1e-8));
 }
 assert.throws(()=>house(21,{decor:{required:[21],opening:0,wall:0}}),/обязательная/);
});
test('2.1 · панорамная рама от пола и угловая пара имеют световые ячейки',()=>{
 const h=house(30);
 assert.ok(h.decor.parts.filter(p=>p.cut).every(p=>Math.min(...p.points.map(q=>q[1]))===0));
 assert.ok(h.decor.glassArea>0);
 const corner=house(35);
 assert.deepEqual(corner.decor.parts.filter(p=>p.cut).map(p=>p.wall),[0,1]);
 assert.ok(corner.decor.glassArea>0);
 const fixed=h.walls.map(w=>w.openings);
 for(const id of [30,35]){
  assert.throws(()=>house(id,{fixed}),/обязательная/);
  const a=house(id,{fixed,decor:{items:[id]}});
  assert.deepEqual(a.walls.map(w=>w.openings),fixed);
  assert.equal(a.decor.parts.length,0);
 }
});
test('2.1 · одиночный угловой фрагмент не принимается',()=>{
 assert.throws(()=>house(35,{decor:{required:[35],wall:1}}),/обязательная/);
 assert.throws(()=>house(35,{plan:'wing'}),/обязательная/);
 assert.throws(()=>house(35,{decor:{required:[9,35]}}),/обязательная/);
});
const garage={plan:'bar',width:10,depth:8,profile:'narrow',pitch:4,deck:'none',grade:0,
 composition:'legacy',floors:1,site:{gate:3.3,gateWidth:6,width:1,depth:8},seed:1};
test('2.1 · ворота требуют отдельного объёма, свободного фасада и проезда',()=>{
 const h=house(175,garage),p=h.decor.parts;
 const gate=p.find(q=>q.cut);
 assert.equal(gate.kind,'garage_door');
 assert.ok(p.some(q=>q.z===0&&q.depth===8));
 assert.equal(p.filter(q=>q.z<0).length,5);
 assert.equal(h.walls[0].openings.filter(o=>o.kind==='entry').length,1);
 for(const extra of [{site:null},{width:12},{grade:5},{fixed:h.walls.map(w=>w.openings)},
  {site:{...garage.site,gateWidth:1}},{site:{...garage.site,obstacles:[[1,3,2,4,1]]}}]){
  assert.throws(()=>house(175,{...garage,...extra}),/обязательная/);
 }
});
