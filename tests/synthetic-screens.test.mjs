import {test} from "node:test";
import lib from "../tools/hybrid/fresh/synth/library.json" with {type:"json"};
import assert from "node:assert/strict";
import {geometryOnly} from "../tools/hybrid/fresh/synth/core.mjs";
const front={plan:'bar',width:12,depth:8,deck:'terrace',span:6,projection:3,grade:0};
const panel={deck:0,side:'left',inset:.3,near:0,far:2.4,height:1.9,thickness:.12};
const make=(p={},c={})=>geometryOnly(lib,{...front,screens:[{...panel,...p}],...c});
test('Различаем свободную панель, примыкание, продолжение стены и неверное направление',()=>{
 const line=b=>({sightlines:{floor:1,tolerance:.1,partitions:[{a:[3.3,0],b,doors:[]}]}});
 const r=make({},line([3.3,3])).metrics.screens[0];
 assert.equal(r.kind,'extension');
 assert.ok(Math.abs(r.ratio-.8)<1e-8);
 assert.equal(make({},line([3.31,3])).metrics.screens[0].kind,'attached');
 assert.equal(make().metrics.screens[0].kind,'attached');
 assert.equal(make({near:.45}).metrics.screens[0].kind,'free');
});
test('Перила, проход на лестницу, навес, повтор стороны и границы',()=>{
 for(const p of [{side:'rear'},{near:-1},{far:4},{inset:0},{inset:2.1},{deck:2},{height:3.2},{far:0},{thickness:0},{typo:1}])
  assert.throws(()=>make(p),/Экран/);
 assert.throws(()=>make({},{screens:[panel,panel]}),/Экран/);
 assert.throws(()=>make({height:2.9},{canopy:true}),/Экран/);
});
test('Конфликт у окна без сдвига, окно за отдельным экраном вне зазора',()=>{
 const fixed=make().walls.map(w=>w.openings);
 fixed[0]=[{kind:'window',u:3.3,b:.6,t:2.4,width:1.2,panes:2},...fixed[0].filter(o=>o.kind==='entry')];
 assert.throws(()=>make({},{fixed}),/Экран/);
 assert.deepEqual(make({near:1.3},{fixed}).walls[0].openings,fixed[0]);
});
const viewStudy={wall:0,floor:1,deck:0,eye:[4.5,1.5,1.5],seat:[4,1.5,1.1],observers:[[-1,4,1.2],[5,4,1.2]]};
test('Экран скрывает точку настила только с одной стороны, след панели вычтен',()=>{
 const h=make({},{viewStudy,sunStudy:{...lib.shadeExample.sunStudy,part:'none'}});
 const v=h.metrics.views;
 assert.deepEqual(v.seat.rays.map(x=>x.state),['screen','clear']);
 assert.equal(v.seat.without,2);
 const area=18-.12*2.4;
 assert.ok(Math.abs(v.deck.sampleArea-area)<1e-8);
 assert.ok(Math.abs(h.metrics.shade.hours[0].decks[0].area-(area-h.r.door*.07))<1e-8);
 assert.throws(()=>make({},{viewStudy:{...viewStudy,seat:[3.3,1,1.1]}}),/Обзор/);
});
test('Разрыв перегородки у примыкания и другой этаж',()=>{
 for(const [floor,from,doors] of [[2,0,[]],[1,.2,[]],[1,0,[{from:0,to:.9,bottom:0,top:2.1}]]]){
  const sightlines={floor,tolerance:.1,partitions:[{a:[3.3,from],b:[3.3,2],doors}]};
  assert.equal(make({},{sightlines}).metrics.screens[0].kind,'attached');
 }
});
test('Дальний торец веранды при десятичном пролёте и обратной оси',()=>{
 const c=lib.verandaExample,deck={...c.decks[0],span:2.6};
 const screens=[{...panel,deck:1,inset:.2,near:.5,far:4.8}];
 const sightlines={floor:1,tolerance:.1,partitions:[{a:[3.6,9],b:[0,9],doors:[]}]};
 const h=geometryOnly(lib,{...c,decks:[deck],screens,sightlines,viewStudy:{wall:5,floor:1,deck:1,eye:[3.3,1,1.55]}});
 assert.equal(h.metrics.screens[0].end,'extension');
 assert.equal(h.screens[0].box.role,'main');
 assert.ok(Math.abs(h.metrics.views.deck.sampleArea-(4.8*2.6-.12*4.3))<1e-8);
});
