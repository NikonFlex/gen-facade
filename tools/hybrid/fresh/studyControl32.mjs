import assert from 'node:assert/strict';
import {generate,Constraint} from './synth/core.mjs';
import {check31} from './synth/check31.mjs';
import {hash} from './pool32.mjs';
import {houseGrammar} from './windowRows32.mjs';
import {choose,control,prepare,openings} from './control32.mjs';

const measure=h=>{
 const {grouped,contrast,axis,groupAxis}=houseGrammar(h);
 return {grouped,contrast,axis,groupAxis};
};
function decorate(lib,input,reference){
 const h=generate(lib,input),audit=check31(h);
 assert.equal(audit.signature,check31(reference).signature);
 assert.deepEqual(openings(h),openings(reference));
 const cuts=(h.decor?.parts??[]).filter(p=>p.cut).map(({wall,opening,cut})=>{
  const origin=h.walls[wall].openings[opening]?.u??0;
  return JSON.stringify([wall,opening,cut.map(([x,y])=>[Math.round((x-origin)*1e6),Math.round(y*1e6)])]);
 });
 return {details:hash(audit.applied.sort()),cuts:hash(cuts.sort())};
}
export function study(lib,row,style){
 const input=prepare(row.project.input),base=generate(lib,input);
 assert.equal(check31(base).signature,row.signature);
 const before=measure(base),decor=row.project.input.decor;
 let original,locked;
 const results=[1,2,3,'axis'].map(k=>{
  const q=choose(base,k);
  const {h,input:next,...r}=control(lib,input,base,q);
  const data={k,q,...r,after:h===base?before:measure(h)};
  if(r.status!=='moved')return data;
  data.hash=hash(openings(h));
  original??=decorate(lib,{...input,decor},base);
  locked??=decorate(lib,{...input,decor,fixed:openings(base)},base);
  const difference=(a,b)=>({details:a.details!==b.details,cuts:a.cuts!==b.cuts});
  data.lock=difference(original,locked);
  try{
   const updated=decorate(lib,{...next,decor},h);
   data.decor=difference(original,updated);
   data.move=difference(locked,updated);
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   data.decor={error:e.message};
  }
  return data;
 });
 return {style,id:row.id,before,results};
}
