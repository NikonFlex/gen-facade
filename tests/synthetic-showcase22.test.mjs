import {test} from 'node:test';
import assert from 'node:assert/strict';
import {choose,volume,proposals} from '../tools/hybrid/fresh/showcase22.mjs';
import {profiles21} from '../tools/hybrid/fresh/synth/styles21.mjs';

test('Один объём в новой палитре не даёт нового дома',()=>{
 const input=proposals(profiles21[0])[0];
 assert.equal(volume(input),volume({...input,theme:999,material:'brick',seed:22}));
 assert.notEqual(volume(input),volume({...input,width:25}));
});
test('Пять разных пропорций и не менее двух сочетаний плана и этажности',()=>{
 for(const profile of profiles21){
  const pool=proposals(profile).map(input=>({input,applied:[profile.items[0]],front:[]}));
  const chosen=choose(pool);
  assert.equal(chosen.length,5);
  assert.equal(new Set(chosen.map(({input:c})=>c.width/c.depth)).size,5);
  assert.ok(new Set(chosen.map(({input:c})=>c.plan+c.floors)).size>=2);
  assert.throws(()=>choose(pool.map(r=>({...r,applied:[]}))));
 }
});
