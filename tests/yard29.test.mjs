import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {alternatives,plots,styles,validate} from '../tools/hybrid/fresh/synth/yard.mjs';
import {paving} from '../tools/hybrid/fresh/synth/yardRoute.mjs';
import {sizeOf} from '../tools/hybrid/fresh/synth/yardGarden.mjs';
import {stairway} from '../tools/hybrid/fresh/synth/yardTerrain.mjs';

const home=options=>geometryOnly(lib,{plan:'bar',width:12,depth:8,grade:0,deck:'none',...options});
const plans=(h,sign=0)=>alternatives(plots[0],styles[0],sign,h);
function clear(plan,[a,b,c,d]){
 const {parking,entry,link,retreat}=plan.zones;
 const plants=plan.items.map(({id,s,x,z})=>{
  const [w,l]=sizeOf(id,s);
  return [x-w/2,z-l/2,x+w/2,z+l/2];
 });
 for(const [x,z,u,v] of [parking,entry,link,retreat,plan.lawn,...plan.beds,...plants,...paving(plan.route).map(p=>p.box)])
  assert.ok(x>=c||u<=a||z>=d||v<=b,[x,z,u,v].join());
}
for(const width of [9,10.5,13.5])test('Подъезд и стыки при ширине '+width,()=>{
 const h=home({width,entryAt:width===10.5 ? .38 : .5});
 for(const sign of [0,1,-1]){
  const choices=plans(h,sign);
  assert.ok(choices.length);
  assert.deepEqual(plans(h,sign),choices);
  for(const plan of choices){
   validate(plan);
   clear(plan,[0,-8,width,0]);
   const {parking,entry,link}=plan.zones;
   assert.equal(entry[3],9);
   assert.equal(parking[3],9);
   assert.ok(link[0]===entry[2]||link[2]===entry[0]);
   assert.ok([entry[0],entry[2]].includes(plan.route[0][0]));
  }
 }
});
const deck={wall:2,u:6,span:5,projection:2,floor:1,cover:false};
test('Задняя пристройка занята и на плоскости, и у стенки',()=>{
 const h=home({depth:9,decks:[deck]});
 for(const plan of plans(h))clear(plan,[3.5,-11,8.5,-9]);
 for(const sign of [-1,1])assert.throws(()=>plans(h,sign),/стенк/);
});
test('Обход двух крыльев на плоскости, отказ на склоне и тесном участке',()=>{
 const h=home(lib.wingExample);
 for(const plan of plans(h)){
  clear(plan,[12,-8,16.5,-1]);
  clear(plan,[2,-13,9,-9]);
 }
 assert.throws(()=>plans(h,-1),/стенк/);
 assert.throws(()=>alternatives(plots[1],styles[0],0,h),/границ/);
});
test('Нельзя одобрить подъезд с узкой стоянкой или оторванным входом',()=>{
 const plan=plans(home({}))[0];
 const {parking,entry}=plan.zones;
 const left=parking[0];
 parking[0]+=1;
 assert.throws(()=>validate(plan));
 parking[0]=left;
 validate(plan);
 entry[3]-=.1;
 assert.throws(()=>validate(plan));
});
test('Площадка сбоку требует места до ограды и обхода по наружной стороне',()=>{
 const h=home({decks:[{...deck,wall:1,u:4,span:4,projection:4}]});
 for(const sign of [-1,0,1]){
  const choices=plans(h,sign);
  assert.ok(choices.length);
  for(const plan of choices)clear(plan,[12,-6,16,-2]);
  assert.throws(()=>alternatives(plots[1],styles[0],sign,h),/границ/);
 }
});
test('Чужую калитку и уклон цоколя нельзя выдать за согласованное размещение',()=>{
 const site={gate:5,depth:9,width:1.3,gateWidth:1.6};
 const h=home({site});
 assert.throws(()=>plans(h),/подход/);
 const sloped=home({grade:-2});
 assert.throws(()=>plans(sloped),/уклон/);
});
test('При повторном пересечении стенки одного марша недостаточно',()=>{
 for(const sign of [-1,1])assert.throws(()=>stairway([[15,1],[15,-12],[14,-8],[13,-13]],sign),/стенк/);
});
test('Передняя пристройка отсекает конфликтную сторону, сохраняя второй обход',()=>{
 for(const u of [2,10]){
  const h=home({decks:[{...deck,wall:0,span:3,u,projection:4}]});
  const choices=plans(h);
  assert.ok(choices.length);
  for(const plan of choices){
   clear(plan,[u-1.5,0,u+1.5,4]);
   assert.equal(plan.route[0][0]>6,u<6);
   const bed=[u-.5,.2,u+.5,.7];
   assert.throws(()=>validate({...plan,beds:[bed,...plan.beds]}),/цветник/);
  }
 }
});
test('gf#851 · консоль над крыльцом пропускает вход и исключает посадки под выносом',()=>{
 const h=home({depth:9,floors:2});
 h.storeys=[{pts:[[0,0],[12,0],[12,9],[0,9]]},
  {pts:[[0,-1.5],[12,-1.5],[12,7],[0,7]]}];
 for(const sign of [-1,0,1]){
  const choices=plans(h,sign);
  assert.ok(choices.length);
  for(const plan of choices){
   validate(plan);
   assert.deepEqual(plan.zones.house,[0,-9,12,0]);
   assert.equal(plan.zones.porch[3],plan.zones.entry[1]);
   assert.ok(plan.items.length);
   for(const [x,z,u,v] of plan.beds)assert.ok(x>=12||u<=0||z>=1.5||v<=0);
   for(const {id,s,x,z} of plan.items){
    const [w,d]=sizeOf(id,s);
    assert.ok(x-w/2>=12||x+w/2<=0||z-d/2>=1.5||z+d/2<=0);
   }
  }
 }
});
test('Въезд при ширине 14 м и сужении у улицы смещается внутрь с обеих сторон',()=>{
 const h=home({width:14,entryAt:.5});
 const plot={ring:[[.8,9],[13.2,9],[20,0],[20,-19],[-6,-19],[-6,0]]};
 const choices=alternatives(plot,styles[0],0,h);
 const sides=new Set();
 for(const plan of choices){
  validate(plan);
  const [x,,u]=plan.zones.parking;
  assert.ok(x>.8&&u<13.2);
  sides.add(x<7);
 }
 assert.equal(sides.size,2);
});
