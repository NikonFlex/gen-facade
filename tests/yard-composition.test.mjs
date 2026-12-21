import test from 'node:test';
import assert from 'node:assert/strict';
import {layout,plots,styles,validate} from '../tools/hybrid/fresh/synth/yard.mjs';
import {sizeOf} from '../tools/hybrid/fresh/synth/yardGarden.mjs';
import {overlaps,inside} from '../tools/hybrid/fresh/synth/yardGeometry.mjs';

function bounds({id,x,z,s}){
 const [w,d]=sizeOf(id,s);
 return [x-w/2,z-d/2,x+w/2,z+d/2];
}
const lawn=[9,4.5,12,7.5];
function assess({items,zones,lawn:grass=lawn}){
 const trees=items.filter(t=>t.id<=155);
 const bothSides=[[3.6,5.35],[6.65,8.5]].every(([x,u])=>{
  const border=items.filter(t=>overlaps(bounds(t),[x,5,u,8.8]));
  return border.length>=2&&border.every(t=>t.id>155);
 });
 const [a,b,c]=zones.retreat;
 return {
  lawn:Number(!items.some(t=>overlaps(grass,bounds(t)))),
  entry:Number(bothSides),
  rear:Number(items.filter(t=>overlaps(bounds(t),[a,b-2,c,b])).length>=2),
  trees:trees.length,
  front:trees.filter(t=>overlaps(bounds(t),[0,0,12,9])).length,
  isolated:trees.filter(t=>!items.some(o=>o!==t&&Math.hypot(o.x-t.x,o.z-t.z)<3.6)).length
 };
}
for(const style of styles)test('Композиция на десяти участках · '+style.name,()=>{
 for(const plot of plots)for(const mode of ['after','adaptive']){
  const {trees,...checks}=assess(layout(plot,style,{mode}));
  assert.ok(inside(plot.ring,lawn));
  assert.ok(trees>=3,plot.name+' деревья');
  assert.deepEqual(checks,{lawn:1,entry:1,rear:1,front:0,isolated:0},plot.name);
 }
});

test('Сравнение сохраняет контур, дом и маршруты, меняет только благоустройство',t=>{
 const totals={before:{},after:{}};
 for(const plot of plots)for(const style of styles){
  const before=layout(plot,style,{mode:'before'}),after=layout(plot,style,{mode:'after'});
  for(const [key,plan] of Object.entries({before,after})){
   const sum=totals[key];
   for(const [k,v] of Object.entries(assess(plan)))sum[k]=(sum[k]??0)+v;
  }
  assert.deepEqual(before.ring,after.ring);
  assert.deepEqual(before.zones,after.zones);
  assert.notDeepEqual(before.items,after.items);
  assert.equal(after.beds.length,5);
  for(const bed of after.beds){
   assert.ok(inside(plot.ring,bed));
   assert.ok(Object.values(after.zones).every(box=>!overlaps(bed,box)));
   assert.ok(after.items.filter(t=>overlaps(bed,bounds(t))).length>=2);
  }
 }
 t.diagnostic(JSON.stringify(totals));
});

test('Цветник нельзя перенести на въезд или оставить его посадки снаружи',()=>{
 const plan=layout(plots[0],styles[0]);
 for(const invalid of [plan.zones.parking,[9,5,11,7],[-10,1,-9,2]]){
  assert.throws(()=>validate({...plan,beds:[invalid,...plan.beds.slice(1)]}),/цветник/i);
 }
});
