import test from 'node:test';
import assert from 'node:assert/strict';
import {hide,mark,choose} from '../tools/hybrid/gf821/frames.mjs';
test('remove only one family at one window during rendering',()=>{
 const parts=[[0,0,45],[1,0,45],[0,2,47],[0,2,39],[0,2,45]].map(([wall,opening,id])=>({wall,opening,id}));
 const h={decor:{parts}};
 assert(mark(h,0,2,'shutters'));
 const alt=hide(h,0,2,'shutters');
 assert(!mark(alt,0,2,'shutters'));
 assert(mark(alt,0,2,'caps'));
 assert.equal(alt.decor.parts.length,3);
 assert.equal(h.decor.parts.length,5);
});
test('leave the original on ties, otherwise prefer a full normal size option',()=>{
 const task={base:{s:50},actions:[
  {scale:1,result:{ok:false,s:100}},
  {scale:.75,result:{ok:true,s:100}},
  {scale:1,result:{ok:true,s:100}}]};
 assert.equal(choose(task),2);
 task.base.s=100;
 assert.equal(choose(task),-1);
});
