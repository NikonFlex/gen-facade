import test from 'node:test';
import assert from 'node:assert/strict';
import library from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {makePlan,checkPlan,planSvg} from '../tools/hybrid/fresh/arch34/plan.mjs';
import {roofInput,roofSvg,roofReport} from '../tools/hybrid/fresh/arch34/roof.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
const lib={...library,materials:{tile_roof:{color:'#393939',svg:'<pattern width="90" height="90" id="roof"/>'},brick:{color:'#aaa'}},themes:[{
 colors:{main:'#ffffff',roof:'#000000',trim:'#ff0000',accent:'#555555',plinth:'#999999'},accent_trim:'#994411'}]};
for(const plan of ['bar','wing','court'])for(const floors of [1,2]){
 test('3.4 · план и кровля '+plan+' × '+floors,()=>{
  const base={plan,floors,width:plan==='bar'?11:14,depth:11,grade:0,entryAt:.5,level:3.15,
   deck:'none',theme:0,texture:false,material:'brick',secondary:'brick',composition:'balanced',roof:'gable',decor:{items:[9]}};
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

import {lightGeometry} from '../tools/hybrid/fresh/arch34/light.mjs';
import {blockHit} from '../tools/hybrid/fresh/synth/shade.mjs';
import {roofAt} from '../tools/hybrid/fresh/synth/core.mjs';
import {pointInPlan} from '../tools/hybrid/fresh/synth/sightlines.mjs';
test('3.4 · луч в каждое крыло и во двор, выше и ниже ската',()=>{
 const h=generate(lib,{plan:'court',width:14,depth:10,roof:'hip',gableForm:'compound',
  deck:'none',grade:0,texture:false,material:'brick',secondary:'brick',theme:0});
 const scene=lightGeometry(h);
 const hit=(x,y,z)=>[scene,...scene.blocks].some(b=>blockHit(b,[x,y,-z],[0,1,0]));
 for(let i=0;i<14;i++)for(let j=0;j<10;j++){
  const x=i+.47,z=j+.47,y=roofAt(h,x,z);
  assert.equal(hit(x,y-.01,z),pointInPlan(h.pts,[x,z]));
  assert.equal(hit(x,y+.01,z),false);
 }
});

test('3.4 · продольный холл, санузел у боковой стены и вертикальные проходы',()=>{
 const plan=makePlan({plan:'bar',floors:2,width:11,depth:12},34100);
 for(const f of plan.floors){
  assert.ok(f.partitions.some(p=>p.a[0]===p.b[0]&&p.doors.length));
  assert.ok(!plan.zones.some(z=>z.use==='bath'&&z.wall===0));
  assert.equal(f.rooms.find(r=>r.name==='Лестница').box[1],0);
 }
});
