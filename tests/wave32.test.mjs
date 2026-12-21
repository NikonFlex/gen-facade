import {test} from 'node:test';
import assert from 'node:assert/strict';
import {angle,shapeKey,overlapDistance,selectShape,dependence,groups} from '../tools/hybrid/fresh/wave32.mjs';

test('area-weighted pitch ignores tessellation and vertical triangles',()=>{
 const a=[0,0,0],b=[1,1,0],c=[0,0,1],p=[.5,.5,.5];
 const flat=[a,[1,0,0],c];
 assert.equal(angle([flat]),0);
 assert.equal(angle([[a,b,c]]),45);
 assert.equal(angle([[a,b,p],[a,p,c],flat,[a,b,[1,0,0]]]),22.5);
 assert.equal(angle([[a,b,[1,0,0]]]),null);
});
test('reflected or scaled polygon has the same key, other form differs',()=>{
 const pts=[[0,0],[6,0],[6,2],[4,2],[4,4],[0,4]];
 const changed=pts.map(([x,y])=>[7-3*y,3*x]).reverse();
 assert.equal(shapeKey(pts),shapeKey(changed.slice(2).concat(changed.slice(0,2))));
 const stretched=pts.map(([x,y])=>[x,3*y]);
 assert.notEqual(shapeKey(pts),shapeKey(stretched));
 assert.equal(shapeKey(pts,true),shapeKey(stretched,true));
 assert.notEqual(shapeKey(pts),shapeKey([[0,0],[1,0],[1,1],[0,1]]));
});
test('components propagate across recipe and geometry, including transitive matches',()=>{
 const rows=[['A','B','C'],['D','B','E'],['D','F','G'],['K','L','M']];
 const labels=groups(rows);
 assert.equal(labels[0],labels[2]);
 assert.notEqual(labels[1],labels[3]);
});
test('joint distribution vs product, degenerate and dependent examples',()=>{
 assert.equal(dependence([1,1,2,2],[0,1,0,1]),0);
 assert.equal(dependence([1,1,2,2],[0,0,1,1]),.5);
 assert.equal(dependence([1,1],[0,1]),0);
});
test('centred silhouettes, crossing slopes, gap limit and volume exclusion',()=>{
 const top=w=>[[0,3],[w,3]];
 assert.equal(overlapDistance(top(6),top(6)),0);
 assert.equal(overlapDistance(top(6),top(12)),.5);
 assert.ok(Math.abs(overlapDistance([[0,2],[4,4]],[[0,4],[4,2]])-2/7)<1e-10);
 const pool=[[0,1,6,'a'],[1,.99,6,'a'],[2,.98,7,'b'],[3,.94,12,'c'],[4,.90,18,'d']]
  .map(([id,score,w,signature])=>({id,score,signature,top:top(w)}));
 const r=selectShape(pool);
 assert.deepEqual(r.rows.map(x=>x.id),[0,3,2,4]);assert.equal(r.missing,1);
});
test('greedy allocation keeps components and at least one source per profile',async()=>{
 const {allocate}=await import('../tools/hybrid/fresh/wave32.mjs');
 const ids=[0,0,0,3,4,0,6,7,8,9,10,10];
 const split=allocate(ids,[1,1,1,1,1,2,2,2,2,2,3,3]);
 assert.deepEqual(split.map((v,i)=>v?i:null).filter(x=>x!==null),[3,6]);
});
test('a rounded distance tie prefers higher score despite floating point cancellation',()=>{
 const pool=[[0,1,16,3.15],[1,.99,9,6],[2,.98,12,3.15],[3,.97,12,6]]
  .map(([id,score,w,h])=>({id,score,signature:String(id),top:[[0,h],[w,h]]}));
 assert.deepEqual(selectShape(pool).rows.map(r=>r.id),[0,1,2,3]);
});
test('holdout cards stay together, direct overlaps are quarantined',async()=>{
 const {purge}=await import('../tools/hybrid/fresh/wave32.mjs');
 const row=(card,shape,volume)=>({card,shape,volume});
 assert.deepEqual(purge([row('a',1,2),row('a',3,4),row('b',1,6),row('c',2,4),row('b',4,6)],
  new Set(['a'])),['B','B','Q','Q','A']);
});
test('ambiguous wall top with duplicate x is rejected',()=>{
 assert.throws(()=>overlapDistance([[0,3],[2,4],[2,5],[5,4]],[[0,2],[5,2]]));
});
