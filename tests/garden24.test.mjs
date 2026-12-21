import test from 'node:test';
import assert from 'node:assert/strict';
import {profiles21} from '../tools/hybrid/fresh/synth/styles21.mjs';
import {styles} from '../tools/hybrid/fresh/synth/yardGarden.mjs';
import {recommendGarden} from '../tools/hybrid/fresh/synth/garden24.mjs';

test('Для каждого профиля дома повторяется выбор сада и видна граница гипотезы',()=>{
 const seen=new Set();
 for(const {id} of profiles21){
  const pair=recommendGarden(id);
  assert.deepEqual(recommendGarden(id),pair);
  assert.match(pair.reason,/^Гипотеза.*[а-я]{4}/);
  assert.ok(styles[pair.index]);
  seen.add(pair.index);
 }
 assert.equal(seen.size,styles.length);
 assert.equal(styles[recommendGarden(5).index].retreat,'nordic');
 assert.equal(styles[recommendGarden(21).index].retreat,'mediterranean');
});

test('Некорректный профиль не подменяется садом по умолчанию',()=>{
 for(const id of [0,25,1.5,'1',undefined])assert.throws(()=>recommendGarden(id),RangeError);
});
