import assert from 'node:assert/strict';
import {profiles21} from '../synth/styles21.mjs';
import {proposals} from '../synth/looks31.mjs';
import {weight} from '../arch34/selection.mjs';
import {checkRelease} from '../corpus33/candidate.mjs';

const rect=[4,5,6,7,8,9,10,11,12,13,15,16,17,18,19,22];
const ids=profiles21.map(p=>p.id),other=ids.filter(i=>!rect.includes(i));
export const slots=ids.flatMap(style=>[1,2].map(floors=>{
 const j=floors-1,k=(rect.includes(style)?rect:other).indexOf(style);
 const plan=rect.includes(style)?k%2===j?'bar':k&2?'court':'wing':k%2===j?'wing':'court';
 const n=2*(style-1)+j;
 return {style,floors,plan,id:'h'+String(n+1).padStart(2,'0'),alternate:Boolean((k>>2&1)^j),seed:35100+n*100};
}));

export function releaseCheck(rows){
 checkRelease(rows,{styles:ids,quota:1});
 rows.forEach(({id,style,plan,floors,alternate},i)=>{
  const {seed,...expected}=slots[i];
  assert.deepEqual({id,style,plan,floors,alternate},expected);
 });
}

const looks=profiles21.map(proposals);
export function styleEvidence(row,plants=[]){
 const options=looks[row.style-1],items=profiles21[row.style-1].items;
 const material=options.some(v=>v.material===row.material),roof=options.some(v=>v.roof===row.roof);
 const garden=items.filter(id=>plants.includes(id));
 const house=items.filter(id=>row.applied.includes(id));
 return {material,roof,matches:+material + +roof,house,garden,items};
}
export function score(row,used,withProfile){
 const {matches,house}=styleEvidence(row);
 const [fresh,,details]=weight(row,used);
 return [...(withProfile?[matches,house.length]:[]),fresh,details];
}
export function choose(rows,used,withProfile){
 const scores=rows.map(r=>score(r,used,withProfile));
 return scores.reduce((best,a,i)=>{
  const b=scores[best],k=a.findIndex((v,j)=>v!==b[j]);
  return k>=0&&a[k]>b[k]?i:best;
 },0);
}
