import {test} from 'node:test';
import assert from 'node:assert/strict';
import {plots,inside,overlaps} from '../tools/hybrid/fresh/synth/yardGeometry.mjs';

test('Десять участков вмещают одинаковую центральную полосу с домом и входом',()=>{
 assert.equal(plots.length,10);
 assert.equal(new Set(plots.map(p=>p.name)).size,10);
 assert.equal(new Set(plots.map(p=>JSON.stringify(p.ring))).size,10);
 for(const {name,ring} of plots){
  const [[left,z],[right,end]]=ring;
  assert.ok(left<=-1&&right>=13&&z===9&&end===9,name);
  assert.ok(inside(ring,[-1,-15,13,9]),name);
  assert.ok(!inside(ring,[0,8,2,9.01]),name);
 }
});

test('Вырез участка пересекает площадку, хотя все углы внутри',()=>{
 const ring=[[0,0],[10,0],[10,10],[4,10],[4,5],[3,5],[3,10],[0,10]];
 assert.ok(!inside(ring,[1,4,9,7]));
 assert.ok(!inside(ring,[1,6,9,7]));
 assert.ok(inside(ring,[1,4,9,5]));
 assert.ok(inside(ring,[4,5,10,10]));
 assert.ok(!inside(ring,[11,0,12,1]));
});

test('Касание наклонной границы допустимо, пересечение и пустая площадь запрещены',()=>{
 const ring=[[0,0],[10,0],[0,10]];
 assert.ok(inside(ring,[0,0,5,5]));
 assert.ok(!inside(ring,[0,0,5,5.001]));
 assert.ok(!inside(ring,[1,1,1,2]));
});

test('Размещение у прохода проверяет зазор в обе стороны',()=>{
 const path=[5.5,2.4,6.5,9];
 for(const [plant,gap,collision] of [
  [[6.49,5,7,6],0,true],[[6.5,5,7,6],0,false],
  [[5,9.2,6,10],.25,true],[[5,9.25,6,10],.25,false],
 ]){
  assert.equal(overlaps(path,plant,gap),collision);
  assert.equal(overlaps(plant,path,gap),collision);
 }
});
