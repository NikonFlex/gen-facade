import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {plans23} from '../tools/hybrid/fresh/plan23.mjs';
import {plots,styles,validate} from '../tools/hybrid/fresh/synth/yard.mjs';
import {compareYards} from '../tools/hybrid/fresh/synth/yardChoice.mjs';
import {stairSpec} from '../tools/hybrid/fresh/synth/approach.mjs';
const input={width:12,depth:9,grade:0,seed:783,roof:'gable',rise:2};
test('Двор 2.4 сохраняет стены и ведёт от калитки до смещённой лестницы',()=>{
 for(const [i,plan] of plans23.entries()){
  const h=geometryOnly(lib,{...input,plan,entryAt:.62,floors:1+i%2,deck:'terrace'});
  const before=structuredClone(h.storeys),stairs=stairSpec(h);
  const rows=compareYards(h,plots[i],styles[i],{sign:i%3-1});
  assert.ok(rows.length);
  for(const {plan,path,view,street,sun} of rows){
   validate(plan);
   const [left,back,right,front]=plan.lawn;
   assert.ok(right-left>=3-1e-8&&front-back>=3-1e-8);
   const {entry,house,porch}=plan.zones;
   assert.deepEqual(house,[0,-9,12,0]);
   assert.equal((entry[0]+entry[2])/2,stairs.x);
   assert.equal(entry[1],stairs.foot);
   assert.ok(porch[0]<entry[0]&&porch[2]>entry[2]);
   assert.ok(path>stairs.foot&&[view,street,sun].every(v=>v>=0&&v<=100));
  }
  assert.deepEqual(h.storeys,before);
 }
});
test('Если участок слишком тесен, результат не заменяется образцом',()=>{
 const h=geometryOnly(lib,{...input,plan:'wing',entryAt:.5,deck:'none'});
 const plot={ring:[[0,9],[12,9],[12,-8],[0,-8]]};
 assert.throws(()=>compareYards(h,plot,styles[0]),/места|границ/);
});
