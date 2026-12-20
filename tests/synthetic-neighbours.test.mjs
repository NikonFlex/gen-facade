import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {groundBounds,plotImage} from '../tools/hybrid/fresh/synth/orientation.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
const rear={id:'A',bounds:[0,12,12,18],top:6};
const make=(neighbours=[rear],options={})=>geometryOnly(lib,{...lib.neighbourExample,neighbours,...options});
test('Сосед сзади · план, прямой свет и три этажа',()=>{
 const a=make(),b=make([]),r=a.metrics.neighbours;
 assert.deepEqual(a.walls,b.walls);
 assert.deepEqual(r.windows.map(o=>o.first.distance),[4,4,4]);
 assert.ok(r.windows[0].first.angle>0&&r.windows[2].first.angle<0);
 assert.ok(a.metrics.daylight.points[0].lux<b.metrics.daylight.points[0].lux);
 assert.deepEqual(r.without,b.metrics.daylight);
 assert.match(plotImage(a),/data-neighbour="0"/);
 assert.ok(groundBounds(a)[3]>18);
});
test('Склон, границы участка и пересечения',()=>{
 const a=make([rear],{grade:10,base:.5});
 assert.equal(a.metrics.neighbours.volumes[0].bottom,-2.3);
 for(const neighbours of [null,[null],[rear,rear],[{...rear,bounds:[0,9,12,18]}],[rear,{...rear,id:'B'}],[{...rear,top:NaN}]]){
  assert.throws(()=>make(neighbours),/Сосед/);
 }
 assert.throws(()=>make([rear],{plot:null}),/Сосед/);
 assert.throws(()=>make([{...rear,top:.2}],{grade:-5,base:.6}),/рельеф/);
});
test('Первый и самый высокий по углу не обязаны совпадать',()=>{
 const far={id:'B',bounds:[0,20,12,24],top:25};
 const [w]=make([far,rear]).metrics.neighbours.windows;
 assert.equal(w.first.id,'A');assert.equal(w.highest.id,'B');
 assert.equal(make([{...rear,bounds:[0,12,5,18]}]).metrics.neighbours.windows[0].first,null);
});
test('Солнце и взгляд пересекают реальный объём с правильным знаком глубины',()=>{
 const sunStudy={latitude:45,longitude:0,utc:0,day:80,hours:[12],front:0,wall:2,deck:0,part:'none',step:.15};
 const viewStudy={wall:2,floor:1,eye:[5.6,2,1.5],observers:[[5.6,12,1.5],[8.4,12,1.5]]};
 const read=n=>make(n,{sunStudy,viewStudy}).metrics;
 const a=read([]),b=read([{...rear,top:12}]);
 assert.ok(a.shade.hours[0].glass.shade<b.shade.hours[0].glass.shade);
 assert.equal(a.views.observers[0].state,'clear');
 assert.equal(a.views.observers[1].state,'opaque');
 assert.notEqual(b.views.observers[0].state,'clear');
});
test('Во дворе собственное крыло перехватывает нормаль',()=>{
 const h=geometryOnly(lib,{plan:'court',width:12,depth:8,deck:'none',grade:0,plot:lib.neighbourExample.plot,
  neighbours:[{id:'W',bounds:[-9,0,-5,9],top:7}]});
 const inside=h.metrics.neighbours.windows.filter(o=>o.wall===3);
 assert.ok(inside.length&&inside.every(o=>o.own));
 assert.ok(h.metrics.neighbours.windows.some(o=>o.wall===7&&o.own===false));
});
