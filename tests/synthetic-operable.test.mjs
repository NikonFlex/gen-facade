import {test} from "node:test";
import assert from "node:assert/strict";
import {geometryOnly} from "../tools/hybrid/fresh/synth/core.mjs";
import lib from "../tools/hybrid/fresh/synth/library.json" with {type:"json"};
const make=(operable,c={})=>geometryOnly(lib,{...lib.operableExample,...c,operable});
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,a+' != '+b);
test('Одинаковые окна, разные механизмы, две грани одной комнаты',()=>{
 const h=make(lib.operableExample.operable),r=h.metrics.operable;
 assert.equal(r.inversions,1);
 assert.equal(r.rooms.find(x=>x.id==='Зал').openableArea,0);
 const fixed=h.walls.map(w=>w.openings);
 for(const preset of ['unknown','fixed','swing','slide']){
  const a=make({preset},{fixed}),m=a.metrics.operable;
  assert.deepEqual(a.metrics.details,h.metrics.details);
  assert.deepEqual(a.walls.map(w=>w.openings),fixed);
  near(m.glassArea,h.metrics.glassArea);
  if(preset==='unknown')assert.equal(m.openableArea,null);
  else if(preset==='slide')assert.ok(m.openableArea>0&&m.openableArea<=m.glassArea/2+1e-8);
  else near(m.openableArea,preset==='fixed'?0:m.glassArea);
 }
});
test('Частичная информация, выход отдельно',()=>{
 const m=make({rooms:{Зал:'swing'}},{deck:'both'}).metrics.operable;
 assert.equal(m.openableArea,null);
 assert.ok(m.knownArea>0&&m.exitGlass>0);
 assert.equal(m.inversions,0);
 assert.equal(m.unknownPairs,1);
});
test('Проверка адреса, формы сетки, хода и соседей',()=>{
 const h=make(null),fixed=h.walls.map(w=>w.openings),o=fixed[2].find(o=>o.panes>=2);
 const sel={wall:2,floor:1,u:o.u,columns:o.panes,rows:1,cells:[{index:0,mode:'slide',travel:.6}]};
 const config=(...windows)=>({preset:'fixed',windows});
 const r=make(config(sel),{fixed}).metrics.operable;
 near(r.openableArea,.6*h.metrics.details[2].items[fixed[2].indexOf(o)].glass/o.panes);
 for(const p of [{rooms:{X:'fixed'}},{preset:'typo'},config(sel,sel),config({...sel,wall:0,u:6}),
  ...[{index:0,mode:'swing'},{index:1,mode:'unknown'},{index:o.panes,mode:'fixed'},
   {index:1,mode:'slide',travel:2}].map(cell=>config({...sel,cells:[...sel.cells,cell]}))])
  assert.throws(()=>make(p,{fixed}),/Створки/);
 assert.throws(()=>make(config(sel),{fixed,grid:'thirds'}),/Створки/);
});
test('Сдвиг влево, вверх и вниз, одна принимающая секция на две створки',()=>{
 const h=make(null,{grid:'thirds'}),fixed=h.walls.map(w=>w.openings);
 const o=fixed[2].find(o=>o.b<3&&o.panes>=2),n=o.panes;
 const run=(...cells)=>make({preset:'fixed',windows:[{wall:2,floor:1,u:o.u,columns:n,rows:3,cells}]},{fixed,grid:'thirds'}).metrics.operable;
 const slide=(index,direction)=>({index,direction,mode:'slide'});
 for(const p of [slide(1,'left'),slide(0,'up'),slide(n,'down')])assert.ok(run(p).openableArea>0);
 assert.throws(()=>run(slide(1,'left'),slide(n,'down')),/Створки/);
 assert.throws(()=>run(slide(n,'left')),/Створки/);
});
