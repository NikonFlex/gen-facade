import test from 'node:test';
import assert from 'node:assert/strict';
import {layout,plots,styles,validate} from '../tools/hybrid/fresh/synth/yard.mjs';
import {inside,overlaps} from '../tools/hybrid/fresh/synth/yardGeometry.mjs';

test('Планировка определяется границами на всех 70 примерах',()=>{
 for(const style of styles){
  const paths=new Set(),parking=new Set(),sides=new Set();
  for(const plot of plots){
   const plan=layout(plot,style);
   const {zones,route,lawn}=plan;
   assert.ok(route?.length>5,plot.name);
   validate(plan);
   assert.ok(inside(plot.ring,lawn)&&lawn[2]-lawn[0]>=3&&lawn[3]-lawn[1]>=3);
   assert.ok(Object.values(zones).every(box=>!overlaps(lawn,box)));
   const [x,z,u,v]=zones.retreat;
   if(plot.name==='Широкий')assert.ok(x>=12||u<=0);
   if(plot.name==='Узкий')assert.ok(v<-8);
   assert.ok(route[0][0]===zones.entry[0]||route[0][0]===zones.entry[2]);
   const [a,b]=route.at(-1);
   assert.ok(a>=x&&a<=u&&b>=z&&b<=v);
   assert.ok(route.some(([a,b],i)=>i&&a!==route[i-1][0]&&b!==route[i-1][1]));
   paths.add(JSON.stringify(route));parking.add(zones.parking[0]);sides.add(route[0][0]);
  }
  assert.equal(sides.size,2);
  assert.ok(paths.size>=7&&parking.size>=4);
 }
});
test('Разрыв, выход из контура и срез через дом отклоняются',()=>{
 const plan=layout(plots[5],styles[0]);
 assert.ok(plan.route);
 for(const route of [plan.route.slice(1),plan.route.slice(0,-1),[plan.route[0],[6,-4],plan.route.at(-1)],[plan.route[0],[-8,-10],plan.route.at(-1)]]){
  assert.throws(()=>validate({...plan,route}),/дорожк/i);
 }
});

test('Отражение участка с вырезом переносит обход и въезд на противоположную сторону',()=>{
 const plot=plots[6];
 const ring=plot.ring.map(([x,z])=>[12-x,z]);
 const mirror={ring:[ring[1],ring[0],...ring.slice(2).reverse()]};
 const a=layout(plot,styles[0]),b=layout(mirror,styles[0]);
 assert.ok(a.route&&b.route);
 assert.equal(a.route[0][0]+b.route[0][0],12);
 assert.equal(a.zones.parking[0]+b.zones.parking[2],12);
 assert.equal(a.zones.retreat[0]+b.zones.retreat[2],12);
});

test('Препятствие на краю мощения при свободной оси блокирует проход',()=>{
 const plan=layout(plots[1],styles[0]);
 const z=plan.route[0][1],x=plan.route[0][0]<6?3:9;
 const bed=[x-.25,z+.34,x+.25,z+.44];
 assert.throws(()=>validate({...plan,beds:[...plan.beds,bed]}),/цветник/i);
 const plant={x,z:z+.41,s:.55,id:173};
 assert.throws(()=>validate({...plan,items:[...plan.items,plant]}),/посадк/i);
 const parking=plan.zones.parking.map((v,j)=>j%2?v:v+.12);
 assert.throws(()=>validate({...plan,zones:{...plan.zones,parking}}),/машине|зона/i);
});
