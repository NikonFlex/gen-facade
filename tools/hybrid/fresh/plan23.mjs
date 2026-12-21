import assert from 'node:assert/strict';
import {generate,Constraint} from './synth/core.mjs';
import {scheme,compose} from './forms22.mjs';

export const plans23=['bar','wing','court','bay','cut'];
const openings=h=>h.walls.map(w=>w.openings);
export function basePlan(lib,plan,floors){
 assert([1,2].includes(floors),'Допустим один или два этажа');
 assert(plans23.includes(plan),'Неизвестный контур');
 return generate(lib,{width:12,depth:9,plan,floors,seed:783,grade:0,deck:'none',roof:'gable',rise:2});
}
export function verifyPlan(base,h,locked){
 assert.equal(h.c.floors,base.c.floors);
 assert.equal(h.c.seed,base.c.seed);
 assert.deepEqual(h.storeys,base.storeys);
 assert.deepEqual(h.walls.map(w=>[w.start,w.end]),base.walls.map(w=>[w.start,w.end]));
 if(locked)assert.deepEqual(openings(h),openings(base));
}
export function variant(lib,base,profile,locked){
 const {plan,floors,width,depth,seed}=base.c;
 const {style,theme,material}=profile;
 const input={plan,floors,width,depth,seed,grade:0,deck:'none'};
 if(theme!=null)input.theme=theme;
 if(material)input.material=material;
 const config=scheme({style,input},0);
 if(locked){
  config.fixed=structuredClone(openings(base));
  config.entryAt=base.c.entryAt;
 }
 let result;
 try{result=compose(lib,config)}catch(e){
  if(!locked||config.deck!=='both'||!(e instanceof Constraint))throw e;
  result={...compose(lib,{...config,deck:'terrace'}),reason:e.message};
 }
 verifyPlan(base,result.h,locked);
 return result;
}
