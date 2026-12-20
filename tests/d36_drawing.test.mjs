import {test} from 'node:test';
import assert from 'node:assert/strict';
import {homes} from '../tools/hybrid/fresh/volumes.mjs';
import {variants} from '../tools/hybrid/fresh/d36.mjs';
import {series,targets} from '../tools/hybrid/fresh/d36_rows.mjs';
import {sheets,plan,levels,mostChanged} from '../tools/hybrid/fresh/d36_drawing.mjs';

test('draw all walls with openings once including oblique walls',()=>{
 for(const h of homes){
  for(const x of Object.values({...variants(h),...series(h)})){
   const list=sheets(x);
   const tags=list.flatMap(d=>d.svg.match(/data-role=/g)||[]);
   assert.equal(tags.length,x.parts.flatMap(p=>p.rows.flat()).length);
   for(const level of levels(x))assert.doesNotMatch(plan(x,level),/NaN|undefined/);
   for(const d of list)assert.doesNotMatch(d.svg,/NaN|undefined/);
  }
  if(h.id===6)continue;
  const {top,low}=series(h);
  assert.deepEqual(mostChanged(top,low),targets[h.id].slice(0,2));
 }
});
test('a guide line is drawn exactly on the changed face at its common elevation',()=>{
 for(const h of homes.slice(0,5)){
  for(const [key,x] of Object.entries(series(h))){
   const [i,j,base]=targets[h.id];
   const drawings=sheets(x,key);
   assert.equal(drawings.filter(d=>d.svg.includes('data-guide')).length,1);
   const d=drawings.find(d=>d.i===i&&d.j===j);
   const first=x.parts[i].rows[j].find(o=>o[5]==='window'&&o[2]>=base);
   const height={top:first[3],middle:(first[2]+first[3])/2,low:first[2]}[key];
   assert.ok(d.svg.includes('data-guide="'+Math.round(height*1000)+'"'));
  }
 }
});
