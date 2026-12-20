import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import test from 'node:test';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import assert from 'node:assert/strict';
const wing={wall:2,from:1,to:7,depth:3,floors:1,roof:'gable',rise:1.55};
const balcony={wall:2,u:4,span:3,floor:3,projection:4,cover:false};
const build=(b={},d={},settings={})=>geometryOnly(lib,{plan:'bar',floors:3,grade:0,roof:'flat',deck:'none',
 wings:[{...wing,...b}],decks:[{...balcony,...d}],...settings});
test('Третий этаж · над одноэтажным крылом, зазор от низа плиты',()=>{
 for(const roof of ['flat','hip','shed','gable']){
  const rise=roof==='flat'?0:2.88,h=build({roof,rise});
  const pair=h.metrics.projection.pairs[0];
  assert.equal(pair.plan.area,9);
  assert.deepEqual(pair.floors,[]);
  assert.equal(pair.vertical.relation,'above');
  assert.ok(Math.abs(pair.slabClearance-(6.4-.16-3.2-rise))<1e-7);
  const fixed=h.walls.map(w=>w.openings);
  assert.deepEqual(build({roof,rise},{},{fixed}).walls,h.walls);
 }
});
test('Отказ при нехватке 1 см до конька, на втором этаже и при пересечении со стеной дома',()=>{
 for(const roof of ['hip','shed','gable'])assert.throws(()=>build({roof,rise:2.89}),/крыл/);
 assert.throws(()=>build({roof:'flat',rise:0},{floor:2}),/крыл/);
 assert.throws(()=>build({floors:2}),/крыл/);
 assert.throws(()=>build({},{across:5,projection:undefined}),/пару стен/);
});
test('Прямоугольный и скошенный выступ со смещённым торцом',()=>{
 const make=bay=>geometryOnly(lib,{plan:'bay',width:14,depth:10,roof:'flat',grade:0,deck:'none',bay});
 const base={left:3,right:9,depth:2};
 for(const [bay,area] of [[base,12],[{...base,faceLeft:4.5,faceRight:8.5},10]]){
  const h=make(bay),p=h.metrics.projection.protrusions[0];
  assert.ok(Math.abs(area-p.area)<1e-7);
  assert.deepEqual(p.polygon,h.pts.slice(3,7));
 }
 for(const bad of [{...base,left:10},{...base,depth:11},{...base,faceLeft:2},{...base,faceRight:NaN}]){
  assert.throws(()=>make(bad),/Выступ/);
 }
 assert.throws(()=>build({},{},{bay:base}),/Выступ/);
});
test('Вид со стороны крепления · под плитой над крылом и у торца эркера',()=>{
 const pair=build().metrics.projection.pairs[0];
 assert.equal(pair.elevation.width,3);
 assert.equal(pair.elevation.overlap,false);
 const bay=geometryOnly(lib,lib.bayExample).metrics.projection.pairs[0];
 assert.equal(bay.elevation.width,3);
 assert.equal(bay.elevation.overlap,true);
 assert.equal(bay.plan.overlap,false);
});
