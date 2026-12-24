import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {generateRows} from '../tools/hybrid/gf861/v3/corpus.mjs';
import {patch,expand} from '../tools/hybrid/gf861/v2/dsl.mjs';
const stream=readFileSync('outputs/gf861-v2/distill/proposals.jsonl','utf8').trim().split('\n');
const h=stream.slice(1).map(s=>JSON.parse(s)).find(x=>x.plan);
test('Each training triplet has one parent, two directly replayable, charged edits',()=>{
 const {rows,graph}=generateRows(h,1);
 assert.equal(rows.length,3);assert.ok(graph.rooms.length);
 assert.equal(rows[0].parent,null);
 for(const child of rows.slice(1)){
  assert.deepEqual(child.dsl,patch(rows[child.parent].dsl,child.changes));
  assert.ok(child.calls>=1&&child.calls<=2);
  assert.notDeepEqual(rows[child.parent].dsl,child.dsl);
  assert.equal(child.passport.ok,child.ok);
  assert.equal(child.intent.length,7);
  assert.doesNotThrow(()=>expand(h,child.dsl));
 }
});
