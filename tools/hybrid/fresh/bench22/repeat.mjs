import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {inputFor,trial,restrained} from './bench.mjs';
import {profiles21} from '../synth/styles21.mjs';

const lib=JSON.parse(readFileSync(process.argv[2]));
const totals=()=>({n:0,loss:0,gain:0,first:0,selected:0,errors:0,overlaps:0,details:{}});
const modes=[totals(),totals()];
function observe(index,p,fixed){
 const t=modes[fixed];
 const pool=Array.from({length:5},(_,j)=>{
  const input=inputFor(index,fixed,j);
  input.width=9.03+1.1*(index%8);
  input.depth=7.03+1.1*Math.floor(index/8);
  input.seed=12001+index;
  input.decor.items=p.items;
  if(fixed)input.fixed.forEach((wall,i)=>wall.forEach((o,k)=>{
   const u=i?[.25,.75][k%2]:[.2,.5,.8][k%3];
   o.u=u*(i%2?input.depth:input.width)+(!i&&k===4&&index%2?.1:0);
  }));
  const r=trial(lib,input);
  if(r.error){t.errors++;return null}
  t.overlaps+=r.overlaps;
  return r;
 });
 const a=pool.find(Boolean),b=pool[restrained(pool)];
 if(!a)return;
 assert.equal(b.windows,a.windows);
 assert(b.conflicts<=a.conflicts&&a.ids.every(id=>b.ids.includes(id)));
 t.n++;t.first+=a.coverage;t.selected+=b.coverage;
 if(b.coverage<a.coverage)t.loss++;
 if(b.coverage>a.coverage){t.gain++;t.details[p.id]=(t.details[p.id]??0)+1}
}
for(let i=0;i<48;i++)for(const p of profiles21)for(const mode of [0,1])observe(i,p,mode);
console.log(JSON.stringify(modes,null,2));
