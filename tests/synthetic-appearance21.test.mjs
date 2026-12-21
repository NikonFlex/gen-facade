import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {geometryOnly,generate,sheet} from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
test('2.1 · независимые режимы света, отказ при конфликте, сохранение дневных измерений',()=>{
 const h=geometryOnly(lib),d=geometryOnly(lib,{decor:{required:[144,145,147,148],kelvin:2700,intensity:1.5}});
 assert.deepEqual(h.walls,d.walls);
 assert.deepEqual(h.metrics,d.metrics);
 assert.equal(d.decor.effects.time,'evening');
 assert.equal(d.decor.effects.kelvin,2700);
 assert.equal(d.decor.effects.intensity,1.5);
 assert.equal(d.decor.effects.windows,true);
 assert.throws(()=>geometryOnly(lib,{decor:{required:[145,146]}}),/освещени/);
 assert.throws(()=>geometryOnly(lib,{decor:{kelvin:200}}),/температур/);
 assert.throws(()=>geometryOnly(lib,{decor:{intensity:-1}}),/Интенсивность/);
 const n=geometryOnly(lib,{decor:{items:[146,145]}});
 assert.equal(n.decor.effects.time,'night');
 assert.ok(n.decor.log.some(r=>r.id===145&&r.status==='skip'));
});
test('2.1 · узор кровли из каталога, повтор и отсутствие подмены материала стен',()=>{
 const house=geometryOnly(lib,{decor:{required:[120],roofPattern:'tile_roof'}});
 assert.equal(house.decor.effects.roofPattern,'tile_roof');
 assert.equal(house.c.material,lib.defaults.material);
 assert.throws(()=>geometryOnly(lib,{decor:{roofPattern:'wood'}}),/кровли/);
 const svg='<pattern id="a" patternUnits="userSpaceOnUse" patternTransform="scale(0.01)" width="30" height="60"><rect width="30" height="60" fill="#776655"/></pattern>';
 const m={color:'#776655',svg},colors={main:'#ccaa99',accent:'#eadac8',trim:'#221100',roof:'#ad8161',plinth:'#ccddee'};
 const full={...lib,materials:{[house.c.material]:m,[house.c.secondary]:m,tile_roof:m},themes:Array.from({length:36},()=>({colors}))};
 const a=generate(full,house.c);
 assert.deepEqual(a,generate(full,a.c));
 assert.match(sheet(a),/data-gf21-pattern="tile_roof"/);
});
test('2.1 · изменение конструкции крыши и повтор без смены проёмов',()=>{
 const input={plan:'bar',roof:'gable',grade:0,deck:'none',width:12,depth:8,rise:3};
 const base=geometryOnly(lib,input);
 for(const id of [122,123]){
  const h=geometryOnly(lib,{...input,decor:{required:[id]}});
  assert.equal(h.planes.length,4);
  assert.deepEqual(h.walls.map(w=>w.openings),base.walls.map(w=>w.openings));
  assert.deepEqual(geometryOnly(lib,h.c),h);
  assert.ok(h.walls[0].top.length>2);
  assert.equal(h.metrics.roofSection.folded,id===122);
  const height=Math.max(...h.walls[0].top.map(([u,y])=>y));
  assert.ok(id===122?height>h.eaves+2.99:height<h.eaves+2.99);
  assert.throws(()=>geometryOnly(lib,{...input,roof:'flat',decor:{required:[id]}}),/крыши/);
  const inactive=geometryOnly(lib,{...input,decor:{items:[id],density:0}});
  assert.deepEqual(inactive.planes,base.planes);
 }
 assert.throws(()=>geometryOnly(lib,{...input,decor:{required:[122,123]}}),/крыши/);
});
