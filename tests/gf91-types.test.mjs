import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {read} from '../tools/hybrid/gf91/data.mjs';
import {checkGrid} from '../tools/hybrid/fresh/arch37/catalogue.mjs';
import {sizeKey} from '../tools/hybrid/gf91/structure.mjs';
import {typeOptions,orderOf,full} from '../tools/hybrid/gf91/types.mjs';

test('same template gets the same increment across all walls and the base remains unchanged',()=>{
 const {dir}=read('train.json')[0];
 const project=JSON.parse(readFileSync(dir+'/project.json'));
 const before=structuredClone(project);
 const options=typeOptions({ctx:{project}});
 assert.deepEqual(before,project);
 assert.equal(options.length,180);
 assert.equal(new Set(options.map(a=>JSON.stringify(a.project.input.fixed))).size,180);
 let passes=0;
 for(const {project:p} of options){
  const mapping=new Map();
  project.input.fixed.forEach((xs,i)=>xs.forEach((o,j)=>{
   const other=p.input.fixed[i][j];
   if(o.kind!=='window')return assert.deepEqual(other,o);
   if(mapping.has(sizeKey(o)))assert.equal(mapping.get(sizeKey(o)),sizeKey(other));
   mapping.set(sizeKey(o),sizeKey(other));
   assert.equal(other.u,o.u);
   assert.equal(other.b,o.b);
  }));
  assert.equal(mapping.size,3);
  assert.equal(p.input.material,'plaster');
  assert.equal(p.input.theme,3);
  try{checkGrid(p.input.fixed);passes++;}catch(e){assert.match(e.message,/оси окна/);}
 }
 assert(passes>0);
});
test('fewer rooms come first and both targets are required',()=>{
 assert(orderOf({rooms:1,windows:2,delta:30},{rooms:2,windows:2,delta:20})<0);
 const state={base:{lux:100}};
 assert(full(state,{ok:true,lux:110,finish:{plaster:100}}));
 assert(!full(state,{ok:true,lux:109,finish:{plaster:100}}));
 assert(!full(state,{ok:true,lux:120,finish:{plaster:95}}));
 assert(!full(state,{ok:false}));
});
