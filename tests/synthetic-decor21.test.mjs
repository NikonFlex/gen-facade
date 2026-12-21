import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as core from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const base={plan:'bar',width:12,depth:8,grade:0,deck:'none',floors:2,composition:'balanced'};
const make=c=>core.geometryOnly(lib,{...base,...c});
const plain=make(),fixed=plain.walls.map(w=>w.openings);
test('2.1 · отсутствие параметра сохраняет старый формат',()=>{
 assert.ok(!Object.hasOwn(plain.c,'decor')&&!Object.hasOwn(plain,'decor'));
 assert.deepEqual(make({decor:{items:[],density:0}}).walls,plain.walls);
});
test('2.1 · доски на обеих гранях, повтор и два способа закрепления',()=>{
 for(const mode of [{fixed},{keep:[{wall:0,openings:fixed[0]}]}]){
  const input={...mode,decor:{required:[9]}},a=make(input);
  assert.deepEqual(a.walls,make(mode).walls);
  assert.deepEqual(a,make(JSON.parse(JSON.stringify(a.c))));
  assert.deepEqual(new Set(a.decor.parts.map(p=>p.wall)),new Set([0,1,2,3]));
  assert.equal(new Set(a.decor.parts.map(p=>p.key)).size,a.decor.parts.length);
  for(const p of a.decor.parts)assert.ok(p.depth>0&&p.z>=0&&p.id===9);
 }
});
test('2.1 · явный конфликт, неизвестные поля, недопустимые значения',()=>{
 assert.throws(()=>make({decor:{required:[5],forbid:[5]}}),/Деталь 5 обязательна и запрещена/);
 for(const decor of [[],{unknown:1},{items:[0]},{items:[9,9]},{density:-1},{density:5},
  {density:'2'},{items:[9],scale:0},{items:[9],color:'red'},{items:[9],wall:99},{families:{foo:3}},
  {items:[9],overrides:{9:{random:true}}},{items:[9],opening:0}]){
  assert.throws(()=>make({decor}),core.Constraint);
 }
});
test('2.1 · явное выключение и журнал, локальное переопределение',()=>{
 const decor={items:[9],density:0};
 assert.equal(make({decor}).decor.parts.length,0);
 const a=make({decor:{items:[9],forbid:[9]}});
 assert.equal(a.decor.parts.length,0);
 assert.ok(a.decor.log.every(r=>r.status==='skip'&&r.reason));
 const b=make({decor:{items:[9],wall:0,overrides:{9:{color:'#bb9933'}}}});
 assert.ok(b.decor.parts.length&&b.decor.parts.every(p=>p.color==='#bb9933'&&p.wall===0));
});
test('2.1 · независимая фиксация и конфликт после смены опоры',()=>{
 const original=make({decor:{items:[9]}}),locks=core.pin21(original,9);
 assert.equal(locks.length,1);
 const next=make({decor:{items:[10],density:0,scale:.8,locks}});
 assert.deepEqual(next.decor.parts,original.decor.parts);
 assert.throws(()=>make({width:15,decor:{locks}}),/опора/);
 assert.throws(()=>make({decor:{locks,forbid:[9]}}),/запрещена/);
 assert.throws(()=>make({decor:{locks:[{...locks[0],parts:[]}]}}),core.Constraint);
});
test('2.1 · приоритет назначений, пересечение и ограничение этажа',()=>{
 const input=make({decor:{required:[9],items:[10]}});
 assert.ok(input.decor.log.some(r=>r.id===10&&r.reason.includes('Пересечение')));
 assert.throws(()=>make({decor:{required:[9,10]}}),/обязательная деталь 10/);
 const restricted=make({decor:{items:[10],floor:2}});
 assert.ok(restricted.decor.parts.length>0);
});
test('2.1 · новое ограждение заменяет только прежние балясины и поручень',()=>{
 const old=core.geometryOnly(lib);
 const after=core.geometryOnly(lib,{decor:{required:[95]}});
 const untouched=h=>h.platforms.filter(p=>p.role!=='trim');
 assert.ok(old.platforms.some(p=>p.role==='trim'));
 assert.equal(after.platforms.filter(p=>p.role==='trim').length,0);
 assert.deepEqual(untouched(after),untouched(old));
 assert.deepEqual(after.walls,old.walls);
 assert.deepEqual(core.geometryOnly(lib,{decor:{items:[95],density:0}}).platforms,old.platforms);
});
test('2.1 · суженная область не разрезает пилястру по центру тяжести',()=>{
 const a=make({decor:{floor:2,items:[5]}});
 assert.equal(a.decor.parts.length,0);
 assert.ok(a.decor.log.every(r=>r.status==='skip'));
});
test('Neon · декоративный профиль оставляет габарит исходному свесу',()=>{
 for(const id of [1,2,7,9,11,16,17]){
  const h=make({roof:'flat',decor:{required:[id]}});
  for(const p of h.decor.parts)assert.ok(p.points.every(q=>q[1]<=h.eaves-.07+1e-8),'id '+id);
 }
});
test('Neon · составные детали садятся на выбранную опору независимо от порядка',()=>{
 for(const pair of [[60,68],[37,39],[37,45],[38,45]]){
  const c={casing:'plain',profile:'narrow',decor:{required:pair}};
  const a=make(c);
  const b=make({...c,decor:{required:[...pair].reverse()}});
  assert.deepEqual(a.decor,b.decor);
  assert.deepEqual([...new Set(a.decor.parts.map(p=>p.id))],pair);
 }
});
test('Neon · пояс не делится по геометрическому центру двух частей',()=>{
 const full=make({decor:{required:[10]}});
 assert.deepEqual(make({decor:{required:[10],floor:2}}).decor.parts,full.decor.parts);
 assert.deepEqual(make({decor:{items:[10],floor:1}}).decor.parts,[]);
});
test('Neon · null отключает оформление, смена палитры сохраняет закреплённый цвет',()=>{
 assert.deepEqual(make({decor:null}),make({}));
 const original=make({colors:{trim:'#882211'},decor:{required:[9]}});
 const locks=core.pin21(original,9);
 assert.deepEqual(make({colors:{trim:'#001122'},decor:{locks}}).decor.parts,original.decor.parts);
});
test('крепление солнцезащиты с учётом наличника 2.1',()=>{
 for(const frame of [37,38])for(const shade of [56,57,58]){
  const h=make({casing:'plain',decor:{required:[shade,frame]}});
  const parts=h.decor.parts.filter(p=>p.id===shade);
  assert.ok(parts.some(p=>h.decor.parts.some(f=>f.wall===p.wall&&f.opening===p.opening&&f.id===frame)));
  assert.ok(parts.every(p=>Number.isFinite(p.z+p.depth)));
 }
});
