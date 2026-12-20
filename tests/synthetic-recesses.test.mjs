import test from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
const build=c=>geometryOnly(lib,{plan:'court',width:12,depth:10,deck:'none',grade:0,roof:'flat',...c});
const rows=(c,f=1)=>build(c).metrics.recesses[f-1].items;
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-7,x+' != '+y);
test('Устье · крайние вершины на опорной прямой и угловые участки',()=>{
 const [d]=rows({});
 assert.equal(d.kind,'recess');
 near(d.mouth,4.8);near(d.depth,5.4);near(d.area,25.92);
 assert.deepEqual(d.walls,[3,4,5]);
 for(const plan of ['bar','cut'])assert.deepEqual(rows({plan}),[]);
 assert.deepEqual(rows({plan:'wing'}).map(x=>x.kind),['corner']);
 assert.deepEqual(rows({plan:'bay'}).map(x=>x.kind),['corner','corner']);
});
test('Частичный навес веранды и два торца',()=>{
 const [p]=rows({...lib.verandaExample,coverRatio:.5});
 near(p.covered,2.4*2.2);near(p.share,2.4*2.2/p.area);
 assert.equal(p.doors.length,2);
 assert.equal(p.crossings.length,1);
 assert.deepEqual(p.doors.map(o=>o.wall),[3,5]);
});
test('Наклонные грани и смещение задней стенки',()=>{
 const recess={left:3,right:8,depth:3,backLeft:4,backRight:9};
 const [p]=rows({recess});
 near(p.area,15);near(p.depth,3);near(p.mouth,5);
 for(const bad of [{right:2},{depth:10},{backRight:4},{foo:1}]){
  assert.throws(()=>build({recess:{...recess,...bad}}),/Углубление/);
 }
 assert.throws(()=>build({plan:'bar',recess}),/Углубление/);
});
test('Плиты двух верхних этажей не удваивают площадь, навес обрезается по устью',()=>{
 const h=build({floors:3,decks:[2,3].map(floor=>({wall:4,u:2.4,span:3,floor,projection:2}))});
 h.metrics.recesses.forEach(({items},i)=>near(items[0].covered,i===2?0:6));
 const [d]=rows({recess:{left:3.6,right:8.4,depth:1.6},decks:[{wall:4,u:2.4,span:2.4,floor:1,projection:3,cover:true}]});
 near(d.covered,1.6*2.4);near(d.share,.5);
});
test('Разделённая стена и неравные крылья',()=>{
 const c={plan:'bar',wings:[{wall:2,from:4,to:8,floors:1,roof:'flat',depth:3,rise:0}],
  decks:[{wall:2,u:1.8,floor:1,span:2.2,projection:1.5}]};
 assert.deepEqual(rows(c).map(p=>p.doors.length),[1,0]);
 assert.deepEqual(rows(c,2),[]);
 const [p]=rows({points:[[0,0],[1,0],[1,1],[.7,1],[.7,.45],[.3,.45],[.3,.8],[0,.8]]});
 assert.equal(p.kind,'complex');
 near(p.area,25.2);
});
test('Два углубления на одной прямой остаются раздельными',()=>{
 const pts=[[0,0],[1,0],[1,1],[.85,1],[.85,.75],[.6,.75],[.6,1],[.4,1],[.4,.6],[.15,.6],[.15,1],[0,1]];
 const list=rows({points:pts});
 assert.equal(list.length,2);
 near(list[0].mouth,3);near(list[1].mouth,3);
 near(list[0].area,7.5);near(list[1].area,12);
});
