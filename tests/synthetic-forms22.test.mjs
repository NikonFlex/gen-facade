import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {scheme,extension,resolveSets} from '../tools/hybrid/fresh/forms22.mjs';
import {profiles21} from '../tools/hybrid/fresh/synth/styles21.mjs';
test('Любой профиль без очага не назначает трубы и не подменяет план',()=>{
 for(const p of profiles21){
  const input={plan:'bar',width:12,depth:8,floors:2,seed:3,decor:{items:p.items}};
  const fixed=[[],[],[],[]];
  const next=scheme({style:p.id,input:{...input,fixed}},1);
  for(const key of ['plan','width','depth','floors','seed'])assert.equal(input[key],next[key]);
  assert.deepEqual(next.fixed,fixed);
  assert(!next.decor.items.some(i=>[114,115].includes(i)));
  assert(!next.wings);
 }
});
test('Изолированные сборки убираются при разных стенах',()=>{
 const rows=[[5,0],[6,0],[7,1],[89,1],[109,2],[116,2],[117,2]];
 assert.deepEqual(resolveSets(rows.map(([id,wall])=>({id,wall,status:'applied'}))),[5,6,7,111,116,117,118,119]);
});
test('Синтетическое крыло не добавляется поверх заданных стен или плана',()=>{
 for(const attr of [{fixed:[[]]},{keep:[{wall:0,openings:[]}]},{points:[[0,0]]}])
  assert.throws(()=>extension({input:attr,style:1},0),/синтетик/);
});
test('При фиксации входа сохраняются его положение, площадка и проёмы',()=>{
 const base={plan:'bar',width:12,depth:8,floors:2,seed:3,deck:'none',entryAt:.5};
 const fixed=geometryOnly(lib,base).walls.map(w=>w.openings);
 for(const lock of [{fixed},{keep:[{wall:0,openings:fixed[0]}]}]){
  const next=scheme({style:1,input:{...base,...lock}},0);
  assert.equal(next.entryAt,base.entryAt);
  assert.equal(next.deck,base.deck);
  assert.deepEqual(geometryOnly(lib,next).walls[0].openings,fixed[0]);
 }
});
