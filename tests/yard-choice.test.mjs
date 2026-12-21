import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {houseInput,plots,styles,validate,layout} from '../tools/hybrid/fresh/synth/yard.mjs';
import {compareYards,chooseYard} from '../tools/hybrid/fresh/synth/yardChoice.mjs';
const h=geometryOnly(lib,houseInput);
test('Уступающий при равной длине не выигрывает',()=>{
 const a={path:12,street:12,sun:10,view:30},b={...a,sun:11};
 assert.equal(chooseYard([a,b],'path'),b);
 assert.equal(chooseYard([b,a],'path'),b);
 assert.throws(()=>chooseYard([a,b],'unknown'));
});
test('Выбор на 70 дворах и трёх поверхностях',()=>{
 const counts={};
 for(const plot of plots)for(const style of styles)for(const sign of [0,1,-1]){
  const rows=compareYards(h,plot,style,{sign});
  counts[rows.length]=(counts[rows.length]??0)+1;
  assert.ok(new Set(rows.map(r=>String(r.plan.zones.retreat))).size>=2,plot.name);
  assert.deepEqual(rows[0].plan,layout(plot,style,sign?{mode:'terrain',sign}:{}));
  for(const r of rows){
   validate(r.plan);
   assert.equal(r.steps,sign?6:0);
   assert.ok(r.path>3.7);
   for(const k of ['street','view','sun'])assert.ok(r[k]>=0&&r[k]<=100);
  }
  for(const k of ['street','view','sun','path']){
   const winner=chooseYard(rows,k);
   const best=['path','street'].includes(k)?Math.min:Math.max;
   assert.equal(winner[k],best(...rows.map(r=>r[k])));
  }
 }
 console.log('Число вариантов и частота',counts);
});
test('№45 повторяет опубликованные лучи и меняет площадку по приоритету',()=>{
 const rows=compareYards(h,plots[6],styles[2],{});
 assert.equal(rows[0].street,100*116/252);
 assert.equal(rows[0].view,0);
 assert.equal(rows[0].sun,100*316/444);
 assert.equal(rows[0].path.toFixed(3),'18.133');
 const hidden=chooseYard(rows,'street');
 assert.ok(hidden.street<rows[0].street&&hidden.path>rows[0].path);
 assert.notDeepEqual(hidden.plan.zones.retreat,rows[0].plan.zones.retreat);
 assert.deepEqual(rows,compareYards(h,plots[6],styles[2],{}));
 const winter=compareYards(h,plots[6],styles[2],{front:180,day:355});
 assert.notEqual(winter[0].sun,rows[0].sun);
 assert.deepEqual(winter[0].plan,rows[0].plan);
});
