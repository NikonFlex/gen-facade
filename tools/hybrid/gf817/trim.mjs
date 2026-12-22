import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {Constraint,generate} from '../fresh/synth/core.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {decorFlags} from '../gf811/decor.mjs';
import {reconstruct} from '../gf816/frames.mjs';
import {detail} from '../gf816/limits.mjs';
import {homes,root} from './control.mjs';

export function inspectTrim(before,project,build=generate){
 let h;
 try{h=build(lib,structuredClone(project.input))}
 catch(e){
  if(e instanceof Constraint)return 'Построение · '+e.message;
  throw e;
 }
 const flags=decorFlags(before,h);
 return flags.length?detail({ok:false,reason:'декор',flags}):'';
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const batch=homes('test');
 let total=0,excluded=0;
 const start=performance.now();
 const data=batch.map(item=>{
  const doc=read(root+'test/'+item.id+'.json');
  assert.equal(doc.key,item.key);
  const h=generate(lib,structuredClone(item.project.input));
  const reasons={};
  for(const {code,x} of doc.actions){
   const reason=inspectTrim(h,reconstruct(item.project,{x}));
   total++;
   if(reason){reasons[code]=reason;excluded++}
  }
  assert(!reasons[5]);
  return {id:item.id,reasons};
 });
 const seconds=(performance.now()-start)/1000;
 save(root+'trim.json',{data,total,excluded,seconds});
 console.log({total,excluded,seconds});
}
