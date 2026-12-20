// Один ручной обмер относительно подписанных размерных цепочек на том же листе.
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {project} from './trace.mjs';
import {span} from './workshop.mjs';
const path='tmp/hybrid/fresh/viewer/workshop/';
const raw=readFileSync(new URL('cottage-trace.json',import.meta.url));
const seed=JSON.parse(raw);
const hex=data=>createHash('sha256').update(data).digest('hex');
assert.equal(hex(raw),'3f25077fa62969ece3a2772e5c0e5e838365aba3bbc8d0feba4797a7c3b38b6a');
assert.equal(hex(readFileSync('tmp/hybrid/fresh/lev/trace.png')),seed.image);
const answer=readFileSync(path+'lev3-given.json');
assert.equal(hex(answer),JSON.parse(readFileSync(path+'projects.json')).lev3.hash.given);
const ordered=r=>[...r.doors,...r.windows].sort((a,b)=>a.offset-b.offset);
function delta(g,h){
 assert.equal(g.role,h.role);
 const [l,r]=span(g),[a,b]=span(h);
 return {role:g.role||'window',axis:g.offset-h.offset,width:g.width-h.width,left:l-a,right:r-b};
}
function compare(t){
 const trial=project(t);
 return JSON.parse(answer).flatMap(ref=>{
  const actual=trial.rows.find(r=>r.side===ref.side);
  assert.equal(actual.length,ref.length);
  const a=ordered(actual),b=ordered(ref);
  assert.equal(a.length,b.length);
  return a.map((g,i)=>({side:ref.side,index:i+1,...delta(g,b[i])}));
 });
}
function stats(items){
 return Object.fromEntries(['axis','width','edge'].map(field=>{
  const errors=items.map(o=>field==='edge'?Math.max(Math.abs(o.left),Math.abs(o.right)):Math.abs(o[field]));
  return [field,{mae:errors.reduce((s,n)=>s+n,0)/errors.length,max:Math.max(...errors),
    within25:errors.filter(x=>x<=.025).length,within50:errors.filter(x=>x<=.05).length}];
 }));
}
function shifts(kind){
 const cases=[];
 const trial=project(seed);
 for(const sign of [-1,1]){
  const n=kind==='frame'?4:seed.gaps.length*2;
  for(let i=0;i<n;i++){
   const t=structuredClone(seed);
   if(kind==='frame')t.frame[i]+=sign;
   else{
    const j=Math.floor(i/2);
    t.gaps[j][1+2*(i%2)+trial.marks[j].edge%2]+=sign;
   }
   cases.push(stats(compare(t)));
  }
 }
 return {count:cases.length,...Object.fromEntries(['axis','width','edge'].map(f=>[f,{
  max:Math.max(...cases.map(x=>x[f].max)),minHits25:Math.min(...cases.map(x=>x[f].within25))
 }]))};
}
const items=compare(seed);
const checks={trace:hex(raw),reference:hex(answer),image:seed.image,unit:'mm',items,
 baseline:stats(items),corners:shifts('frame'),boundaries:shifts('gap')};
const json=JSON.stringify(checks,(key,v)=>['axis','width','left','right','max','mae'].includes(key)&&typeof v==='number'?Math.round(v*1e7)/1e4:v,2);
writeFileSync('docs/hybrid/trace-check.json',json+'\n');
console.log(json);
