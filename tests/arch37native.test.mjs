import test from 'node:test';
import assert from 'node:assert/strict';
import {catalogue,checkGrid} from '../tools/hybrid/fresh/arch37/catalogue.mjs';
import {schedule,dimensions} from '../tools/hybrid/fresh/arch37/shape.mjs';

test('Габариты компактных домов и вторая схема у всех трёх выступов',()=>{
 const jobs=schedule(391000,0,true);
 for(const floors of [1,2]){
  const batch=jobs.filter(j=>j.floors===floors);
  const small=batch.filter(j=>j.small);
  assert.equal(small.length,2);
  for(const s of small){
   assert.equal(s.outline,'bar');
   const d=dimensions(s.outline,s.seed,s.small);
   assert.ok([d.width,d.depth].every(x=>x>=7&&x<=8));
  }
  for(const outline of ['t','bay','annex'])
   assert.equal(batch.filter(j=>j.outline===outline&&j.alternate).length,2);
 }
});

test('Санузел, жилые окна и привязка краёв до отбора',()=>{
 const windows=[.28,1.55,.83,1.03].map((b,i)=>({u:2.012+i*3,kind:'window',
  width:[1.6,1.1,1.37,1.33][i],b,t:2.37,panes:1}));
 const h={walls:[{index:0,length:13,openings:windows,margins:[.45,.45]}],
  r:{pier:.38},c:{level:3,rooms:windows.map((o,i)=>({wall:0,from:i*3,to:i*3+3,floor:1,
   use:['living','bath','bedroom','kitchen'][i]}))}};
 const fixed=catalogue(h);
 checkGrid(fixed);
 const [living,bath,bedroom,kitchen]=fixed[0];
 assert.ok(bath.b>=1.45&&living.b<=.4);
 assert.equal(+(bedroom.t-bedroom.b).toFixed(2),+(kitchen.t-kitchen.b).toFixed(2));
 bath.u+=.011;
 assert.throws(()=>checkGrid(fixed));
});

test('Тесное окно не сужает весь ряд на метр',()=>{
 const windows=[1,2.4].map((width,i)=>({u:1+i*4,kind:'window',width,b:.3,t:2.4}));
 const house={walls:[{index:0,length:8,openings:windows,margins:[.45,.45]}],
  r:{pier:.38},c:{level:3,rooms:[{wall:0,from:0,to:8,floor:1,use:'living'}]}};
 assert.throws(()=>catalogue(house),/ширины/);
});
