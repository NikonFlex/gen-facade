import {test} from 'node:test';
import {fitGrid,matchPositions} from '../tools/hybrid/fresh/synth/spacing.mjs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import assert from 'node:assert/strict';
test('Интервалы, зажатая сетка, разная ширина и невозможное сочетание',()=>{
 const cell=(lo,hi,width=1)=>({lo,hi,width});
 const g=fitGrid([cell(1,2),cell(3,5),cell(6,7)],0,9,.4);
 assert.deepEqual(g.axes,[1,4,7]);
 assert.equal(g.trivial,false);
 assert.equal(fitGrid([cell(1,1),cell(4,4)],0,6,.4).locked,true);
 assert.equal(fitGrid([cell(2,4)],0,6,.4).pitch,null);
 assert.throws(()=>fitGrid([cell(1,1),cell(3,3,3)],0,4,.4),/Сетка/);
 assert.throws(()=>fitGrid([cell(1,1),cell(4,4),cell(8,8)],0,10,.4),/Сетка/);
});
test('Взаимно однозначное сопоставление осей, пропуски с обеих сторон',()=>{
 const m=matchPositions([0,2,2.1,8],[.01,2.09,9],.12);
 assert.equal(m.matched,2);
 assert.equal(m.unpaired,2);
 assert.equal(m.missing,1);
 assert.ok(Math.abs(m.mae-.34)<1e-8);
 assert.equal(matchPositions([1],[],.1).mae,null);
});
const example=(mode,patch={},c={})=>geometryOnly(lib,{...lib.spacingExample,...c,spacing:{wall:2,floor:1,mode,...patch}});
test('Равные размеры, число и контрольные оси не участвуют в выборе',()=>{
 const a=example('wall'),b=example('rooms'),r=example('compare').metrics.spacing;
 assert.equal(r.index,2);
 assert.notDeepEqual(r.wall.axes,r.rooms.axes);
 const strip=h=>h.walls.map(w=>w.openings.map(({u,...o})=>o));
 assert.deepEqual(strip(a),strip(b));
 assert.equal(a.metrics.glassArea,b.metrics.glassArea);
 assert.deepEqual(example('wall',{reference:r.rooms.axes}).walls,a.walls);
 assert.deepEqual(example('rooms',{reference:r.wall.axes}).walls,b.walls);
 assert.deepEqual(example('rooms',{}, {fixed:a.walls.map(w=>w.openings)}).walls,a.walls);
});
test('Ошибки режима, стены, этажа и контрольной разметки',()=>{
 for(const patch of [{wall:10},{floor:3},{mode:'other'},{bad:true},{reference:[3,3]},{reference:[-1]},{reference:[17]}])
  assert.throws(()=>example('compare',patch),/Сетка/);
});
test('Сохраняем закреплённое окно у самой границы и оцениваем альтернативы без движения',()=>{
 const c=structuredClone(lib.spacingExample);
 c.width=c.rooms[1].to=12;
 const openings=[1.5,5.45,6.85].map(u=>({kind:'window',width:1,panes:2,b:.6,t:2.55,u}));
 const keep=[{wall:2,openings}];
 const a=example('compare',{}, {...c,keep});
 for(const h of [a,example('wall',{}, {...c,fixed:a.walls.map(w=>w.openings)})]){
  const r=h.metrics.spacing;
  assert.equal(r.selected,'locked');
  assert.equal(r.rooms.axes.length,3);
  assert.deepEqual(h.walls[2].openings,openings);
 }
});
test('Глухая зона разрывает единую сетку, сохраняет локальную и явный отказ',()=>{
 const c=structuredClone(lib.spacingExample);
 c.rooms[0].to=4;c.rooms[1].from=12;
 c.rooms.push({wall:2,floor:1,from:4,to:12,use:'storage'});
 const patch={rooms:c.rooms,pitch:1.9};
 const r=example('compare',{},patch).metrics.spacing;
 assert.equal(r.wall.phase,'intervals');
 assert.equal(r.rooms.axes.length,4);
 assert.throws(()=>example('wall',{},patch),/нет единого шага/);
});
