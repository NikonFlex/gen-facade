import assert from 'node:assert/strict';
import test from 'node:test';
import {guard,topology,selectFresh} from '../tools/hybrid/gf815/scan.mjs';
test('typed edges cross storeys and walls without making unrelated windows neighbours',()=>{
 const nodes=[[0,1,2],[0,1,8],[0,2,2],[1,1,2]].map(([wall,floor,u],i)=>({
  wall,floor,u,width:1,height:1.5,room:i<2?'a':String(i),axes:[5]
 }));
 const edges=topology(nodes,.01);
 assert.deepEqual(edges.axis,[[0,2]]);
 assert.deepEqual(edges.mirror,[[0,1]]);
 assert.deepEqual(edges.neighbour,[[0,1]]);
 assert.deepEqual(edges.room,[[0,1]]);
 assert.equal(edges.size.length,6);
});
test('new failed rules and lost decoration veto successful geometry',()=>{
 const base={flags:[null,true,false]};
 const answer={ok:true,flags:[true,true,false]};
 assert.equal(guard(base,answer,[]).ok,true);
 assert.equal(guard(base,answer,[{id:2}]).ok,false);
 assert.equal(guard(base,{...answer,flags:[false,true,true]},[]).ok,false);
 assert.equal(selectFresh([{key:'a'},{key:'b'},{key:'b'}],new Set(['a'])).length,1);
});
