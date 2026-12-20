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
