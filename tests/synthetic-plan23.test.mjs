import {test,assert,lib as raw} from './gf21-fixtures.mjs';
import {basePlan,variant,verifyPlan} from '../tools/hybrid/fresh/plan23.mjs';
const swatch={color:"#aaaaaa",svg:'<pattern id="a" width=".25" height=".15"><rect fill="#aaaaaa"/></pattern>'};
const lib={...raw,themes:Array.from({length:36},()=>({colors:{main:"#eeeeee",accent:"#aa8866",trim:"#333333",plinth:"#777777",roof:"#555555"}})),materials:Object.fromEntries([raw.defaults.material,"stone","slats"].map(k=>[k,swatch]))};

test('Один контур при разном оформлении, входах и кровлях',()=>{
 const base=basePlan(lib,'bar',2);
 const homes=[1,8,15].map(i=>variant(lib,base,{style:i},false).h);
 for(const h of homes)assert.deepEqual(h.storeys,base.storeys);
 assert.equal(new Set(homes.map(h=>h.c.deck)).size,3);
 assert.notDeepEqual(homes[0].walls[0].openings,homes[2].walls[0].openings);
 homes[0].storeys[0].pts[0][0]+=.001;
 assert.throws(()=>verifyPlan(base,homes[0],false));
});
test('Замок сохраняет проёмы на всех стенах и ловит миллиметр',()=>{
 const base=basePlan(lib,'wing',1);
 const {h}=variant(lib,base,{style:15},true);
 verifyPlan(base,h,true);
 h.walls[0].openings[0].u+=.001;
 assert.throws(()=>verifyPlan(base,h,true));
});
test('Ограничение этажности действует на входе опыта',()=>{
 for(const n of [0,1.5,3,'2'])assert.throws(()=>basePlan(lib,'bar',n),/этаж/);
});
test('При конфликте с фиксированными окнами убирается только балкон',()=>{
 const base=basePlan(lib,'bar',2);
 const result=variant(lib,base,{style:8},true);
 assert.match(result.reason,/проём|выход/);
 assert.equal(result.h.c.deck,'terrace');
 verifyPlan(base,result.h,true);
});

import {refine,slide} from '../tools/hybrid/fresh/refine23.mjs';
test('Верхнее окно сдвигается на ось. Дверь и исходная раскладка неизменны',()=>{
 const row=[{u:2,kind:'window',b:1,width:1},{u:2.3,kind:'window',b:4,width:1},{u:5,kind:'exit',b:3,width:1}];
 assert.deepEqual(slide(row,3,.4).map(o=>o.u),[2,2,5]);
 assert.equal(row[1].u,2.3);
 assert.deepEqual(slide(row,3,.2),row);
});
test('В новом варианте нет садовых объектов, автоматических труб и балкона без выхода',()=>{
 const base=basePlan(lib,'bar',2);
 for(const style of [5,8,15,19,24]){
  const old=variant(lib,base,{style},true);
  const next=refine(lib,base,old,style);
  verifyPlan(base,next.h,true);
  assert(!next.h.balcony);
  assert(!next.input.decor.items.some(id=>id>=149||[114,115].includes(id)));
  if(style===8)assert.match(next.reason,/выход/);
 }
});
test('Craftsman на прямоугольнике меняет крышу по этажности, люкарна требует места',()=>{
 for(const n of [1,2]){
  const base=basePlan(lib,'bar',n);
  const old=variant(lib,base,{style:19},false);
  const next=refine(lib,base,old,19);
  assert.equal(next.input.roof,n===1?'hip':'gable');
  if(n===2)assert.equal(next.h.decor.rooftop?.id,125);
 }
});
test('Неон · навес сохраняется, фигурные формы не назначаются вслепую',()=>{
 const base=basePlan(lib,'court',2);
 for(const id of [2,8,10,21]){
  const old=variant(lib,base,{style:id},true);
  const next=refine(lib,base,old,id);
  assert(next.input.canopy);
  assert(!next.input.decor.items.some(i=>i>=22&&i<=36));
 }
});
test('На вогнутом плане есть альтернатива простой двускатной крыше',()=>{
 const base=basePlan(lib,'wing',1);
 const result=refine(lib,base,variant(lib,base,{style:11},false),11);
 assert(result.input.fold>0);
});
