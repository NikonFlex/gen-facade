import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnoseChoice} from '../tools/hybrid/gf861/audit/evidence.mjs';

test('distinguish a permutation from a changed menu and a changed recommendation', () => {
 const prediction = {prompt:'brief',logits:[0,3,2,1,0,0,0,0,0,0]};
 const next = {prompt:'brief\nfeedback',logits:[1,4,0,3,2,0,0,0,0,0]};
 const once={choices:[{...prediction,digits:[1,2,3]}],portfolio:[]};
 const loop={choices:[{...prediction,digits:[1]},{...next,digits:[3,4]}],portfolio:[]};
 const pair=[prediction,next];
 assert.deepEqual(diagnoseChoice(once,loop,pair),{
  firstDigit:1,changedSet:true,changedRecommendation:false,
 });
 loop.choices[1].digits=[3,2];
 assert.throws(()=>diagnoseChoice(once,loop,pair));
 next.logits[2]=2.5;
 assert.equal(diagnoseChoice(once,loop,pair).changedSet,false);
 loop.choices[0].prompt='different context';
 assert.throws(()=>diagnoseChoice(once,loop,pair));
});
