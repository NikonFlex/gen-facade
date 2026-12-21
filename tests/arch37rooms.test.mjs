import test from 'node:test';
import assert from 'node:assert/strict';
import library from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {diagnose,roles} from '../tools/hybrid/fresh/arch34/facadeStudy.mjs';
import {checkPlan} from '../tools/hybrid/fresh/arch35/plan.mjs';
import {makePlan} from '../tools/hybrid/fresh/arch37/rooms.mjs';

const lib={...library,materials:{tile_roof:{color:'#393939'},brick:{color:'#aaa'}},themes:[{
 colors:{main:'#ffffff',roof:'#000000',trim:'#ff0000',accent:'#555555',plinth:'#999999'},accent_trim:'#994411'}]};
function house(floors,width,y,projection,left,right){
 const depth=y+projection;
 const points=[[0,0],[width,0],[width,y],[right,y],[right,depth],[left,depth],[left,y],[0,y]];
 return {plan:'wing',width,depth,floors,points:points.map(([x,z])=>[x/width,z/depth]),
  grade:0,entryAt:.5,level:3.15,deck:'none',theme:0,texture:false,material:'brick',secondary:'brick',
  composition:'balanced',roof:'hip',gableForm:'compound',decor:{items:[9]},
  plot:{bounds:[-10,-9,25,22],front:180,streets:{front:[0]}}};
}
const cases={t:[12,5.1,3.5,3,9],annex:[15,6.6,4,8.2,13.2],bay:[12,8.5,.7,2.7,5.4]};
for(const [kind,dims] of Object.entries(cases))for(const floors of [1,2]){
 test('3.7 · комнаты, окна и свет '+kind+' × '+floors,()=>{
  const input=house(floors,...dims),plan=makePlan(input,371000+floors);
  const h=generate(lib,{...input,rooms:plan.zones,roles:roles(lib,input)});
  assert.equal(plan.alternate,false);
  checkPlan(plan,h);
  const study=diagnose(h,plan,new Map());
  assert.ok(Number.isFinite(study.light)&&study.light>0);
  for(const f of plan.floors){
   const room=f.rooms.find(r=>r.box[3]===input.depth);
   assert.equal(room.use,'living');
   assert.ok(room.box[3]-room.box[1]>=3);
   assert.ok(plan.zones.some(z=>z.id===room.id&&z.wall===4));
   assert.ok(study.floors[f.floor-1].lights.some(p=>p.id===room.id));
  }
 });
}
test('3.7 · смещённый торец не подменяется прямоугольным',()=>{
 const input=house(2,...cases.t);
 input.points[4][0]-=.1;
 assert.throws(()=>makePlan(input,371000),/контур/);
});
