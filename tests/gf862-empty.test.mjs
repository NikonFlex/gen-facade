import test from 'node:test';
import assert from 'node:assert/strict';
import {empty} from '../tools/hybrid/gf862/core/plans.mjs';
test('plan source has metric context and fixed entrance but no facade or baseline',()=>{
 const plan=empty(0,9620000);
 assert.ok(plan.neighbours[0].top>0);
 assert.equal(plan.doors[0][0].kind,'entry');
 assert.ok(plan.zones.length>0);
 assert.doesNotMatch(JSON.stringify(plan),/fixed|window|style|lux|profile|roof|rhythm/);
});
