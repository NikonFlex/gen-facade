import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {generate,Constraint} from './core.mjs';
const read=p=>JSON.parse(readFileSync(p,'utf8'));
export function loadCases(){
 const [catalog,base]=process.argv.slice(2),lib=read(catalog);
 function sample(split){
  const n=split==='court'?32:128;
  const dir=join(base,split),entries=read(join(dir,'manifest.json'));
  assert.equal(n,entries.length);
  const set=entries.map(e=>generate(lib,read(join(dir,'house-'+e.seed+'.settings.json'))));
  assert.ok(set.every(h=>(h.c.plan==='court')===(split==='court')));
  return set;
 }
 function experiment(set,options,measure){
  const values=[],reasons=new Map();
  for(const a of set){
   const fixed=a.walls.map(w=>w.openings);
   try{
    const h=generate(lib,{...a.c,...options,fixed,roles:a.brief.roles});
    assert.deepEqual(h.walls,a.walls);
    values.push(measure(h,a));
   }catch(e){
    if(!(e instanceof Constraint))throw e;
    reasons.set(e.message,1+(reasons.get(e.message)??0));
   }
  }
  return {values,reasons:JSON.stringify(Object.fromEntries(reasons))};
 }
 return {lib,sample,experiment};
}
export const sum=(list,f)=>list.reduce((v,o)=>v+f(o),0);
export const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-7,x+' != '+y);
