import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {inputFor,pick,score,restrained} from './bench.mjs';

const sums=['coverage','vertical','regular','conflicts','area','windows','overlaps','skips'];
function totals(){
 return {n:0,empty:0,blocked:0,pick:[0,0,0,0,0],...Object.fromEntries(sums.map(k=>[k,0]))};
}
function add(t,r,j){
 t.n++;
 t.pick[j]++;
 if(!r.ids.length)t.empty++;
 if(r.conflicts)t.blocked++;
 for(const k of sums){
  assert(Number.isFinite(r[k])&&r[k]>=0);
  t[k]+=r[k];
 }
}
function init(){
 return {all:totals(),first:totals(),coverage:totals(),joint:totals(),guard:totals(),variants:Array.from({length:5},totals),
  errors:{},emptyPlans:0,changed:0,strict:0,worseCoverage:0,worseThanBestCoverage:0,moreConflicts:0,
  moreWindows:0,fewerWindows:0,examples:{}};
}
export function summarize(rows,n){
 assert.equal(rows.length,2*n);
 const modes=[init(),init()];
 for(const [index,{i,fixed,batch}] of rows.entries()){
  assert.equal(2*i+fixed,index);
  assert(fixed===0||fixed===1);
  assert.equal(batch.length,5);
  const t=modes[fixed],items=inputFor(i,fixed,0).decor.items;
  const pool=batch.map((r,j)=>{
   if(r.error){t.errors[r.error]=(t.errors[r.error]??0)+1;return null}
   assert.equal(new Set(r.ids).size,r.ids.length);
   assert(r.ids.every(id=>items.includes(id)));
   assert.equal(r.coverage,r.ids.length/items.length);
   assert(r.vertical<=1&&r.regular<=1&&r.conflicts<=r.skips&&r.area<=1);
   if(fixed){
    assert.equal(r.vertical,i%2?2/3:1);
    assert.equal(r.regular,i%2?.5:1);
    assert.equal(r.windows,17);
   }
   add(t.all,r,j);
   add(t.variants[j],r,j);
   return r;
  });
  const a=pick(pool,()=>0),b=pick(pool,r=>r.coverage),c=pick(pool,score);
  if(a<0){t.emptyPlans++;continue}
  add(t.first,pool[a],a);
  add(t.coverage,pool[b],b);
  add(t.joint,pool[c],c);
  const d=restrained(pool);
  add(t.guard,pool[d],d);
  if(fixed)assert.equal(c,b);
  const x=pool[a],y=pool[c];
  assert(score(y)+1e-12>=score(x));
  const outcomes={changed:c!==a,strict:score(y)>score(x)+1e-12,
   worseCoverage:y.coverage<x.coverage,worseThanBestCoverage:y.coverage<pool[b].coverage,
   moreConflicts:y.conflicts>x.conflicts,moreWindows:y.windows>x.windows,fewerWindows:y.windows<x.windows};
  for(const [key,yes] of Object.entries(outcomes))if(yes){
   t[key]++;
   t.examples[key]??={i,first:a,coverage:b,joint:c};
  }
 }
 return modes;
}
function report(){
 const [out,...inputs]=process.argv.slice(2);
 const rows=inputs.flatMap(path=>readFileSync(path,'utf8').trim().split('\n').map(s=>JSON.parse(s)));
 const [free,fixed]=summarize(rows,10000);
 writeFileSync(out,JSON.stringify({free,fixed},null,2)+'\n');
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)report();
