import test from 'node:test';
import assert from 'node:assert/strict';
import {composition,projection,lossOf,attach} from '../tools/hybrid/gf820/scan.mjs';

const nodes=[{index:1,u:1},{index:2,u:4},{index:3,u:4}];
const edges={mirror:[[0,1]],axis:[[1,2]],neighbour:[]};
test('check both partners of each mirror, vertical line and row',()=>{
 const graph={nodes,edges};
 assert.match(composition(graph,[1]),/симметр/);
 assert.match(composition(graph,[1,2]),/оси/);
 assert.equal(composition(graph,[1,2,3]),'');
 assert.match(composition({nodes,edges:{...edges,mirror:[],neighbour:[[0,1]]}},[2,3]),/ряд/);
});
test('count overlapping projected boxes once, measure the worst room',()=>{
 const p={points:[[0,0],[1,1]]},q={points:[[.5,.5],[1.5,1.5]]};
 assert.equal(projection([p,p,q]),1.75);
 assert.equal(lossOf({a:100,b:100},{a:93,b:110}).loss,7);
 assert.throws(()=>lossOf({a:1},{}));
});
test('local options preserve the original project and forbidden codes',()=>{
 const base={input:{decor:{items:[1],forbid:[39],overrides:{1:{scale:1}}}}};
 const p=attach(base,{code:54,scale:.75},3);
 assert.deepEqual(p.input.decor.overrides[54],{wall:3,scale:.75});
 assert.deepEqual(base.input.decor.items,[1]);
 assert.throws(()=>attach(base,{code:39,scale:1},3));
});
