import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {partitionFaces} from '../tools/hybrid/fresh/synth/sightlines.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};

test('Переходы · меняется только стык и площадь перегородки',()=>{
 const fixed=geometryOnly(lib,lib.wingExample).walls.map(w=>w.openings);
 for(const [key,area] of Object.entries({closed:0,low:1.5,raised:1.2,one:2.1,two:4.2})){
  const sightlines={floor:1,tolerance:.1,partitions:[],joins:[{wall:1,doors:lib.joinExamples[key]}]};
  const h=geometryOnly(lib,{...lib.wingExample,fixed,sightlines});
  assert.deepEqual(h.walls.map(w=>w.openings),fixed);
  const solid=partitionFaces(h).filter(p=>p.wall===1).reduce((a,p)=>a+Math.hypot(p.b[0]-p.a[0],p.b[1]-p.a[1])*(p.high-p.low),0);
  assert.ok(Math.abs(7*h.c.level-solid-area)<1e-7);
  assert.ok(h.metrics.wingLinks);
 }
});
test('Торец перегородки не может проходить сквозь дверной проём крыла',()=>{
 const joins=[{wall:1,doors:lib.joinExamples.one}];
 const join=y=>geometryOnly(lib,{...lib.wingExample,sightlines:{floor:1,tolerance:.1,partitions:[{a:[9,y],b:[12,y],doors:[]}],joins}});
 assert.throws(()=>join(3),/проём стыка/);
 assert.doesNotThrow(()=>join(2.5));
});
test('Развёртки · неизвестный план отличается от глухой стены',async()=>{
 const {joinImage}=await import('../tools/hybrid/fresh/synth/sightlines.mjs');
 const render=partitions=>joinImage(geometryOnly(lib,{...lib.wingExample,sightlines:{floor:1,tolerance:.1,partitions}}));
 assert.match(render(null),/нет плана/);
 assert.doesNotMatch(render([]),/нет плана/);
});
test('Разные уровни нельзя смешивать в сравнении, пустая выборка не даёт ноль',async()=>{
 const {compareWingLinks}=await import('../tools/hybrid/fresh/synth/wing-links.mjs');
 const h=geometryOnly(lib,lib.wingExample);
 assert.equal(compareWingLinks(h,h).comparable.delta,null);
 assert.throws(()=>compareWingLinks(h,geometryOnly(lib,{...lib.wingExample,level:3.4})),/этаж/);
});
test('Выше крыла нет развёртки, проёмы различаются на схеме',async()=>{
 const {joinImage}=await import('../tools/hybrid/fresh/synth/sightlines.mjs');
 const render=(floor,joins=[])=>joinImage(geometryOnly(lib,{...lib.wingExample,sightlines:{floor,tolerance:.1,partitions:[],joins}}));
 assert.equal(render(2),null);
 assert.match(render(1,[{wall:1,doors:lib.joinExamples.one}]),/#57a38b/);
 assert.match(render(1,[{wall:1,doors:lib.joinExamples.low}]),/#dfad62/);
});
test('D89 · passageSize меняет классификацию метрового прохода без перекройки дома',()=>{
 const joins=[{wall:1,doors:lib.joinExamples.one}];
 const count=minWidth=>geometryOnly(lib,{...lib.wingExample,passageSize:{minWidth},
  sightlines:{floor:1,tolerance:.1,partitions:[],joins}}).metrics.wingLinks.floors[0].count;
 assert.equal(count(1),1);
 assert.equal(count(1.01),0);
});
