import test from 'node:test';
import assert from 'node:assert/strict';
import {layout,plots,styles,validate} from '../tools/hybrid/fresh/synth/yard.mjs';

test('Один дом, 10 контуров, 7 разных расстановок на каждом',()=>{
 assert.equal(new Set(plots.map(p=>JSON.stringify(p.ring))).size,10);
 assert.equal(styles.length,7);
 for(const plot of plots){
  const variants=new Set();
  for(const style of styles){
   const plan=layout(plot,style);
   validate(plan);
   assert.deepEqual(plan,layout(plot,style));
   assert.ok(plan.items.some(t=>t.z < -8));
   assert.ok(plan.items.some(t=>t.z > 0));
   assert.deepEqual(plan.zones.house,[0,-8,12,0]);
   assert.deepEqual(plan.zones.entry,[5.35,2.4,6.65,9]);
   assert.equal(plan.zones.parking[3],9);
   const [x,,,z]=plan.zones.retreat;
   assert.ok(z<-8||x>=12||plan.zones.retreat[2]<=0);
   variants.add(JSON.stringify(plan.items.map(t=>t.id)));
  }
  assert.equal(variants.size,7);
 }
});
test('Запрещены посадки на проходе, парковке, за границей и друг на друге',()=>{
 const plan=layout(plots[0],styles[0]);
 for(const [x,z] of [[6,6],[plan.zones.parking[0]+1,6],[100,100],[plan.items[0].x,plan.items[0].z]]){
  assert.throws(()=>validate({...plan,items:[...plan.items,{id:151,s:1,x,z}]}),/посадк/i);
 }
});

import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {houseInput} from '../tools/hybrid/fresh/synth/yard.mjs';

const source=file=>readFileSync(new URL('../tools/hybrid/fresh/synth/'+file,import.meta.url),'utf8');

test('Площадь дома и проход совпадают с геометрией генератора',()=>{
 const h=geometryOnly(JSON.parse(source('library.json')),houseInput);
 const {zones}=layout(plots[0],styles[0]);
 const bounds=points=>{
  const xs=points.map(p=>p[0]),zs=points.map(p=>p[1]);
  return [Math.min(...xs),Math.min(...zs),Math.max(...xs),Math.max(...zs)];
 };
 assert.deepEqual(bounds(h.storeys[0].pts.map(([x,z])=>[x,-z||0])),zones.house);
 assert.deepEqual(bounds(h.metrics.approach.paving.flat()),zones.entry);
});
test('Переключение удаляет оба материала грунта и текстуру одиночного материала',()=>{
 const release=runInNewContext(source('scene.mjs')+'\nrelease');
 let count=0;
 const resource=()=>({dispose(){count++}});
 const materials=[[resource(),resource()],{...resource(),map:resource()}];
 release({traverse:visit=>materials.forEach(material=>visit({isMesh:true,geometry:resource(),material}))});
 assert.equal(count,6);
});
