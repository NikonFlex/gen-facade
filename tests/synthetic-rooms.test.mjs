import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const common={floor:1,from:0,id:'зал'};
const a={...common,wall:1,to:8,use:'kitchen',floorArea:32,sill:1.12,head:2.4};
const b={...common,wall:2,to:12,use:'living',sill:.32,head:2.55};
const make=(rooms,opts={})=>geometryOnly(lib,{plan:'bar',rooms,...opts});
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-8);
test('Угловая комната · две зоны, один знаменатель, независимый выбор по ширине',()=>{
 const h=make([a,b]),[r]=h.metrics.rooms;
 assert.deepEqual(make([b,a]).metrics.rooms,[r]);
 assert.equal(r.id,'зал');
 assert.equal(r.zones.length,2);
 near(r.glassArea,h.metrics.walls[1].levels[0].glassArea+h.metrics.walls[2].levels[0].glassArea);
 near(r.glassToFloor,r.glassArea/32);
 near(r.heightSpan,.95);
 near(r.primary.width,Math.max(...r.zones.flatMap(z=>z.formats.map(o=>o.width))));
 assert.ok(r.crossWall.every(p=>Math.abs(p.heightDelta)>.94));
 const fixed=h.walls.map(w=>w.openings);
 assert.deepEqual(make([a,b],{fixed}).walls,h.walls);
 assert.throws(()=>make([{...a,head:2.5},b],{fixed}),/отметк/i);
});
test('Разные этажи и противоречивые входные данные',()=>{
 for(const z of [{floor:2},{floorArea:31},{optional:1},{id:' '},{sill:2.5,head:2.6},{glassTarget:-1}]){
  assert.throws(()=>make([a,{...b,...z}]));
 }
 assert.throws(()=>make([{...b,glassTarget:.1}]),/площад/i);
 assert.throws(()=>make([{...a,glassTarget:.1},{...b,glassTarget:.2}]));
 assert.throws(()=>make([{...a,wall:0,to:6}]),/границ/i);
});
test('Оконное стекло отдельно от выхода, глухой участок разрешён явно',()=>{
 const [r]=make([{...b,floor:2,wall:0}]).metrics.rooms;
 assert.ok(r.exitGlass>0);
 assert.equal(r.glassToFloor,null);
 const roles=['street','blank','garden','side'];
 const h=make([{...a,optional:true},b],{roles});
 assert.equal(h.metrics.rooms[0].zones[0].windows,0);
 assert.equal(h.metrics.rooms[0].heightSpan,null);
 assert.throws(()=>make([{...a,optional:true}],{roles}),/комнат/i);
});
test('Цель стекла участвует в выборе, фиксированный дом только измеряется',()=>{
 const low=make([{...a,glassTarget:.09},b]),high=make([{...a,glassTarget:.5},b]);
 assert.ok(low.metrics.rooms[0].glassArea<high.metrics.rooms[0].glassArea);
 assert.ok(low.choice.candidates.some(v=>v.loss?.rooms>0));
 const fixed=low.walls.map(w=>w.openings);
 assert.deepEqual(make([{...a,glassTarget:.5},b],{fixed}).walls,low.walls);
});
test('Верхняя граница площади и межэтажного перекрытия',()=>{
 for(const z of [{floorArea:0},{floorArea:97},{to:2,glassTarget:.6},{head:3},{sill:.05}]){
  assert.throws(()=>make([{...a,...z}]));
 }
 assert.throws(()=>make([a,{...b,id:'кухня',floorArea:70}]));
 assert.throws(()=>make([{...b,use:'storage',floorArea:20,glassTarget:.2}]));
});
test('Равная ширина и разная высота · выбор не зависит от высоты',()=>{
 const fixed=make([a,b]).walls.map(w=>w.openings);
 for(const i of [1,2])for(const o of fixed[i])if(o.b<3.2)o.width=.6;
 assert.equal(make([b,a],{fixed}).metrics.rooms[0].primary.wall,1);
});
test('Подбор ширин по стеклу не сдвигает оси, целевой вариант прозрачен',()=>{
 const h=make([{...a,glassTarget:.22},b]);
 const options=h.choice.candidates.filter(v=>v.fitted&&!v.rejection);
 assert.equal(options.length,5);
 assert.ok(options.some(v=>v.loss.rooms<1e-7));
 assert.ok(options.every(v=>Number.isFinite(v.roomRatios[0])));
 const both=make([{...a,glassTarget:.22},b],{target:.19});
 assert.ok(Math.abs(both.metrics.windowRatio-.19)<=lib.layout.targetTolerance);
});
test('Крайние паузы измеряются от границ зоны, сравнение высот отделено от стены',()=>{
 const h=geometryOnly(lib,lib.roomExample);
 const r=h.metrics.rooms[0],z=r.zones[0];
 assert.ok(z.gaps.every(x=>x>=0&&x<=z.run));
 near(z.gaps.reduce((s,x)=>s+x,0)+z.formats.reduce((s,x)=>s+x.width,0),z.run);
 near(r.crossWallSpan,.95);
 assert.throws(()=>make([{...a,to:2,glassTarget:.07}]),/площад/);
});
test('Недостижимо малая цель сохраняет отклонение и корректные ширины',()=>{
 const input=structuredClone(lib.roomExample);
 input.rooms[0].glassTarget=.02;
 const h=geometryOnly(lib,input);
 assert.ok(h.metrics.rooms[0].error>.01);
 assert.ok(h.metrics.rooms[0].zones.every(z=>z.formats.every(o=>o.width>=lib.layout.minWidth)));
});
