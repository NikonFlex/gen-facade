import {test} from 'node:test';
import assert from 'node:assert/strict';
import {pairTrial,mask,control} from '../tools/hybrid/fresh/pairs21.mjs';

test('60 и 68 применены вместе на первом доме',()=>{
 assert.equal(pairTrial(60,68,0),3);
 assert.equal(control(1),true);
});
test('пропуск на одной стороне не отменяет другую, неизвестный исход не считается пропуском',()=>{
 const rows=[{id:5,status:'skip',reason:'нет места'},{id:6,status:'applied'}];
 assert.equal(mask(rows,5,6),2);
 assert.equal(mask(rows,6,5),1);
 assert.throws(()=>mask(rows,5,7));
 assert.throws(()=>mask([{id:5,status:'skip'},rows[1]],5,6));
});
test('проверка границ в мировых координатах не пропускает повёрнутые пересечения',async()=>{
 const {envelope,intersects}=await import('../tools/hybrid/fresh/synth/decor21.mjs');
 const box=(angle,x,z)=>{
  const w={start:[x,z],end:[x+Math.cos(angle),z+Math.sin(angle)],length:1};
  return envelope(w,{points:[[0,0],[1,0],[1,1],[0,1]],z:0,depth:.1});
 };
 const a=box(Math.PI/4,0,0);
 assert.equal(intersects(a,box(-Math.PI/4,0,.7)),true);
 assert.equal(intersects(a,box(Math.PI/4,0,.4)),false);
 assert.equal(intersects(a,box(0,5,0)),false);
 assert.equal(intersects(box(0,0,0),box(0,1,0)),false);
});
