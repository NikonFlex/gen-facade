import test from 'node:test';
import assert from 'node:assert/strict';
import library from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {diagnose,roles} from '../tools/hybrid/fresh/arch34/facadeStudy.mjs';
import {checkPlan} from '../tools/hybrid/fresh/arch35/plan.mjs';
import {dimensions} from '../tools/hybrid/fresh/arch37/shape.mjs';
import {makePlan} from '../tools/hybrid/fresh/arch37/rooms.mjs';
import {alternate} from '../tools/hybrid/fresh/arch37/alternate.mjs';

const lib={...library,materials:{tile_roof:{color:'#393939'},brick:{color:'#aaa'}},themes:[{
 colors:{main:'#ffffff',roof:'#000000',trim:'#ff0000',accent:'#555555',plinth:'#999999'},accent_trim:'#994411'}]};

function degrees({rooms,partitions}){
 return rooms.map(({box:[x,y,r,d]})=>partitions.filter(({a,b,doors})=>
  doors.length&&x<=a[0]&&y<=a[1]&&r>=b[0]&&d>=b[1]).length).sort((a,b)=>a-b);
}
for(const kind of ['t','bay','annex'])for(const floors of [1,2]){
 test('3.7 · кухня в выступе, доступ и свет '+kind+' × '+floors,()=>{
  const seed=391000+floors;
  const input={plan:'wing',...dimensions(kind,seed),floors,grade:0,entryAt:.5,level:3.15,deck:'none',
   theme:0,texture:false,material:'brick',secondary:'brick',composition:'balanced',roof:'hip',
   gableForm:'compound',decor:{items:[9]},plot:{bounds:[-10,-9,25,22],front:180,streets:{front:[0]}}};
  const base=makePlan(input,seed),plan=alternate(input,seed);
  assert.deepEqual(plan.pts,base.pts);
  assert.deepEqual(plan,alternate(input,seed));
  assert.equal(plan.alternate,true);
  const h=generate(lib,{...input,rooms:plan.zones,roles:roles(lib,input)});
  checkPlan(plan,h);
  const study=diagnose(h,plan,new Map());
  assert.ok(Number.isFinite(study.light)&&study.light>0);
  for(const [i,f] of plan.floors.entries()){
   assert.notDeepEqual(degrees(f),degrees(base.floors[i]));
   assert.ok(f.rooms.some(r=>r.name==='Холл'));
   const rear=f.rooms.find(r=>r.box[3]===input.depth);
   assert.equal(rear.use,i?'bedroom':'kitchen');
   assert.ok(study.floors[i].lights.some(p=>p.id===rear.id));
  }
  plan.floors[0].partitions.find(p=>p.doors.length).doors=[];
  assert.throws(()=>checkPlan(plan,h),/двер/);
 });
}
