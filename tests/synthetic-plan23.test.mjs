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
