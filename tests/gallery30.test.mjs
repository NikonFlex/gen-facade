import test from 'node:test';
import assert from 'node:assert/strict';
import {volumeKey,verifySelection} from '../tools/hybrid/fresh/select30.mjs';

const shape={storeys:[{pts:[[0,0],[12,0],[12,8],[0,8]]}],c:{roof:'flat',rise:.4,level:3.2}};
test('Перекраска, имя плана и перестановка начала обхода не создают новый объём',()=>{
 const copy=structuredClone(shape);
 copy.c.material='brick';
 copy.c.plan='new';
 copy.storeys[0].pts.reverse();
 assert.equal(volumeKey(shape),volumeKey(copy));
 copy.storeys.push(shape.storeys[0]);
 assert.notEqual(volumeKey(shape),volumeKey(copy));
});
test('Нельзя добрать пять проектов копиями и скрыть дефицит профиля',()=>{
 const rows=Array.from({length:5},()=>({style:1,key:'same'}));
 assert.throws(()=>verifySelection(rows),/1.*4/);
});

import {retaining} from '../tools/hybrid/fresh/synth/yardGrading.mjs';
import {plots} from '../tools/hybrid/fresh/synth/yard.mjs';

test('Узкий участок со ступенями у границы не даёт бесконечные стойки и отрицательные размеры',()=>{
 for(const x of [-2.45,14.45,5])for(const sign of [-1,1]){
  const boxes=[];
  const solid=()=> (center,size)=>{
   boxes.push({center,size});
   return {rotation:{}};
  };
  retaining(plots[1].ring,[[x,1],[x,-14]],sign,0,solid);
  assert.ok(boxes.length>0);
  assert.ok(boxes.every(b=>b.center.every(Number.isFinite)));
  assert.ok(boxes.every(b=>b.size.every(n=>n>0)));
 }
});
