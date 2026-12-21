import test from 'node:test';
import assert from 'node:assert/strict';
import library from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {diagnose,roles} from '../tools/hybrid/fresh/arch34/facadeStudy.mjs';
import {checkPlan} from '../tools/hybrid/fresh/arch35/plan.mjs';
import {compact} from '../tools/hybrid/fresh/arch37/compact.mjs';

const colors={main:'#ede7da',roof:'#333333',trim:'#555555',accent:'#555555',plinth:'#999999'};
const lib={...library,themes:[{colors,accent_trim:colors.trim}],materials:{brick:{color:colors.main}}};
const base={plan:'bar',entryAt:.5,deck:'none',grade:0,level:3.15,texture:false,material:'brick',
 theme:0,secondary:'brick',composition:'balanced',roof:'gable',decor:{items:[9]},
 plot:{bounds:[-9,-8,18,19],front:180,streets:{front:[0]}}};
const byName=(floor,name)=>floor.rooms.find(r=>r.name===name);

for(const floors of [1,2])for(const [width,depth,seed] of [[7,7,0],[8,8,1],[7.05,7.95,1],[8,7,0]]){
 test(`3.7 · компактный дом ${width} × ${depth} · этажей ${floors}`,()=>{
  const c={...base,width,depth,floors};
  const plan=compact(c,seed),[first,second]=plan.floors;
  assert.deepEqual(compact(c,seed),plan);
  assert.notDeepEqual(compact(c,1-seed).zones,plan.zones);
  for(const name of ['Прихожая','Спальня','Санузел','Кухня','Гостиная'])assert.ok(byName(first,name));
  if(second){
   for(const name of ['Лестница','Санузел'])assert.deepEqual(byName(first,name).box,byName(second,name).box);
   const [x,y,a,b]=byName(first,'Лестница').box;
   assert.ok(a-x>=2&&b-y>=3);
  }else assert.equal(byName(first,'Лестница'),undefined);
  const h=generate(lib,{...c,roles:roles(lib,c),rooms:plan.zones});
  checkPlan(plan,h);
  const doors=h.walls.flatMap(w=>w.openings).filter(o=>o.kind!=='window');
  assert.deepEqual(doors.map(o=>o.kind),['entry']);
  const study=diagnose(h,plan,new Map());
  for(const f of plan.floors){
   const lights=study.floors[f.floor-1].lights;
   assert.ok(lights.length>=2&&lights.every(p=>Number.isFinite(p.lux)&&p.lux>0));
  }
 });
}

test('3.7 · защита размеров компактной схемы и единственного входа',()=>{
 const c={...base,width:7,depth:8,floors:1};
 for(const bad of [{width:6.95},{depth:8.05},{width:7.01},{plan:'wing'},{floors:3},
  {points:[[0,0],[1,0],[.9,1],[0,1]]},{deck:'terrace'},{entryAt:.4},{decks:[{wall:2}]}]){
  assert.throws(()=>compact({...c,...bad},1),/План/);
 }
});
