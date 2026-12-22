import test from 'node:test';
import assert from 'node:assert/strict';
import {aligned,crop,edits} from '../tools/hybrid/gf812/render.mjs';

test('only initially aligned windows of a storey are compared',()=>{
 const w={kind:'window',u:1,b:.9,t:2.4,width:1.2};
 const xs=[w,{...w,u:4},{...w,kind:'entry'},{...w,t:2.5},{...w,b:3.2,t:5.4}];
 assert.deepEqual(aligned(xs,3),[[0,1]]);
 const p={fixed:[xs],theme:1,decor:{items:[1]}};
 const variants=edits(p,0,[0,1]);
 assert.equal(variants.find(v=>v.name==='single10').input.fixed[0][0].t,2.5);
 assert.equal(variants.find(v=>v.name==='both10').input.fixed[0][1].t,2.5);
 assert.equal(w.t,2.4);
});

test('one frame anchored to the source, missing view rejected',()=>{
 const o={u:1,width:1.2,t:2.4};
 assert.match(crop('<svg viewBox="1 2 3 4"/>',o),/ -3 1.2 1.2"/);
 assert.throws(()=>crop('<svg/>',o));
});

test('unseen joint edits have both broken and aligned controls',async()=>{
 const {stress}=await import('../tools/hybrid/gf812/render.mjs');
 const o={t:2,width:1};
 const vs=stress({fixed:[[o,{...o}]]},0,[0,1]);
 assert.deepEqual(vs.map(v=>v.input.fixed[0].map(x=>x.t)),[[2,2.15],[2.15,2.15],[2,2.3],[2.3,2.3]]);
 assert.equal(vs[0].input.fixed[0][1].width,1.1);
});
