import test from 'node:test';
import assert from 'node:assert/strict';
import {slots,makeHouse,briefs} from '../tools/hybrid/gf861/panel.mjs';

test('24 независимых задания, без окон и подсказок, участок и одна дверь',()=>{
 assert.equal(slots.length,24);
 assert.equal(briefs.length,4);
 assert.equal(new Set(slots.map(v=>v.outline)).size,6);
 for(const slot of slots){
  const h=makeHouse(slot,0);
  assert.equal(h.project.input.fixed,null);
  assert.equal(h.doors.flat().length,1);
  assert.equal(h.doors.flat()[0].kind,'entry');
  assert.deepEqual(h.plan.zones,h.project.input.rooms);
  assert.ok(h.project.input.neighbours.length>0);
  assert.deepEqual(h,makeHouse(slot,0));
 }
});
