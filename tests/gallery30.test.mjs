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

import {samples30} from '../tools/hybrid/fresh/synth/samples30.mjs';
import {generate,sheet} from '../tools/hybrid/fresh/synth/core.mjs';
import {garden25} from '../tools/hybrid/fresh/synth/project25.mjs';
import {execFileSync} from 'node:child_process';

test('Учебные проекты строят план, фасады и участок',()=>{
 const cmd='from tools.hybrid.fresh.synthetic import catalog,SRC; import json; print(json.dumps(catalog(SRC/"library.json")))';
 const lib=JSON.parse(execFileSync('python3',['-c',cmd]));
 const yard={garden:'0',plot:0,grade:0,front:0,day:172,priority:'base'};
 for(const [label,input] of samples30){
  const house=generate(lib,input);
  assert.match(sheet(house),/<svg/,label);
  assert.ok(garden25(house,yard,{style:1}).rows.length,label);
 }
});

test('Разные размеры одной планировки на одном участке недостаточны',()=>{
 const rows=Array.from({length:5},(_,i)=>({style:1,key:'shape'+i,plan:'bar',floors:1,plot:'same'}));
 assert.throws(()=>verifySelection(rows),/Профиль 1.*plan/);
});

test('Полметра по обеим осям и другая отделка не меняют тип дома',async()=>{
 const {nearVolume}=await import('../tools/hybrid/fresh/select30.mjs');
 const a={plan:'bar',floors:1,roof:'hip',width:10,depth:8,material:'brick'};
 const b={...a,width:10.5,depth:7.5,material:'wood'};
 assert.ok(nearVolume(a,b));
 assert.ok(!nearVolume(a,{...b,width:11}));
 assert.ok(!nearVolume(a,{...b,floors:2}));
 assert.ok(!nearVolume(a,{...b,roof:'shed'}));
});
