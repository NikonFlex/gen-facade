import test from 'node:test';
import assert from 'node:assert/strict';
import library from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {makePlan,checkPlan,planSvg} from '../tools/hybrid/fresh/arch34/plan.mjs';
import {roofInput,roofSvg,roofReport} from '../tools/hybrid/fresh/arch34/roof.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
const lib={...library,materials:{brick:{color:'#aaa'}},themes:[{
 colors:{main:'#ffffff',roof:'#000000',trim:'#ff0000',accent:'#555555',plinth:'#999999'},accent_trim:'#994411'}]};
for(const plan of ['bar','wing','court'])for(const floors of [1,2]){
 test('3.4 · план и кровля '+plan+' × '+floors,()=>{
  const base={plan,floors,width:plan==='bar'?11:14,depth:11,grade:0,entryAt:.5,level:3.15,
   deck:'none',theme:0,texture:false,material:'brick',composition:'balanced',roof:'gable',decor:{items:[9]}};
  const layout=makePlan(base,34000);
  const c=roofInput(base,12,34000);
  const h=generate(lib,{...c,rooms:layout.zones,roles:lib.plans[plan].points.map((_,i)=>i?'side':'street')});
  checkPlan(layout,h);
  assert.ok(roofReport(h).explanation);
  assert.equal(h.c.gableForm==='compound',plan!=='bar');
  assert.match(roofSvg(h),/<svg/);
  assert.match(planSvg(layout,h,1),/Гостиная/);
  if(floors===2){
   const bad=structuredClone(layout);
   bad.floors[1].rooms.find(r=>r.name==='Лестница').box[0]+=.3;
   assert.throws(()=>checkPlan(bad,h));
  }
  for(const p of layout.floors[0].partitions)p.doors=[];
  assert.throws(()=>checkPlan(layout,h));
 });
}
