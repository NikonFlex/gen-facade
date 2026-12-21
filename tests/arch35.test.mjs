import test from 'node:test';
import assert from 'node:assert/strict';
import {slots,releaseCheck,choose,styleEvidence} from '../tools/hybrid/fresh/arch35/series.mjs';
import {garage} from '../tools/hybrid/fresh/arch35/garage.mjs';

test('3.5 · 24 пары с разными контурами и схемами, без потери профиля',()=>{
 const rows=slots.map((s,i)=>({...s,signature:i}));
 releaseCheck(rows);
 for(const key of ['bar','wing','court'])for(const alternate of [true,false]){
  const group=rows.filter(s=>s.plan===key&&s.alternate===alternate);
  assert.equal(group.length,8);
  assert.equal(group.filter(s=>s.floors===2).length,4);
 }
 assert.throws(()=>releaseCheck(rows.slice(1)));
 assert.throws(()=>releaseCheck(rows.map((s,i)=>i===1?{...s,signature:0}:s)));
});

test('3.5 · профиль влияет на выбор, сад не компенсирует отсутствие деталей дома',()=>{
 const base={style:6,material:'wood',roof:'gable',hits:[],applied:[]};
 const style=styleEvidence(base,[156,149]);
 assert.equal(style.matches,2);
 assert.deepEqual(style.garden,[149,156]);
 const candidates=[{...base,material:'metal',applied:[1,2]},base];
 assert.equal(choose(candidates,[],true),1);
 assert.equal(choose(candidates,[],false),0);
});

test('3.5 · гараж строго в зоне машины с выходом к дорожке и к воротам',()=>{
 const zones={parking:[1,3.35,4.4,9],link:[4.4,4,6,5]};
 assert.equal(garage(zones,false),null);
 assert.equal(garage(zones,true).side,1);
 assert.throws(()=>garage({...zones,parking:[1,4,4,9]},true));
 assert.throws(()=>garage({...zones,link:[5,4,6,5]},true));
});
