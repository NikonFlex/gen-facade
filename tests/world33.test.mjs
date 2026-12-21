import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {readFileSync} from 'node:fs';
import {describe} from '../tools/hybrid/fresh/world33/scene.mjs';
const source=JSON.parse(readFileSync(new URL('./fixtures/gf29/8-4.json',import.meta.url)));
const cards=[{id:source.yard.house,style:8}];
const build=(extra={},input={})=>describe(lib,cards,'G1',{...source,
 input:{...source.input,decor:null,...input},yard:{...source.yard,...extra}},geometryOnly);
test('одинаковая площадка с соседом и без',()=>{
 const a=build({row:2}),b=build({row:2},{neighbours:[]});
 assert.deepEqual(a.plan,b.plan);
 assert.equal(a.neighbours[0].windows,3);
 const two=build({row:2},{plot:{...source.input.plot,streets:{front:[0],right:[1]}}});
 assert.equal(two.neighbours[0].windows,4);
 assert.ok(a.garden.sun<b.garden.sun);
 assert.equal(a.garden.sunWithoutNeighbours,b.garden.sun);
});
test('проект с недоступным двором требует исправления',()=>{
 for(const bad of [{row:1000},{plot:1},{front:180},{day:0},{unknown:true}])
  assert.throws(()=>build(bad));
});
test('террасированный сад и уклон при доме различаются',()=>{
 assert.equal(build({grade:1},{neighbours:[]}).garden.steps,6);
 const outside=build({grade:1},{neighbours:[],grade:2});
 assert.equal(outside.mode,'site');
 assert.equal(outside.garden,null);
});
