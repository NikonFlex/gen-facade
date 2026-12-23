import test from 'node:test';
import assert from 'node:assert/strict';
import {outline,modes,ordering,split} from '../tools/hybrid/gf825/run.mjs';

test('reject train duplicates even when contours are translated, rotated or traversed in reverse',()=>{
 const a=[[0,0],[5,0],[5,2],[0,2]], b=[[2,6],[2,1],[4,1],[4,6]];
 assert.equal(outline(a),outline(b.slice().reverse()));
 const one={id:'a',key:outline(a)},two={id:'b',key:outline(b)},three={id:'c',key:'other'};
 assert.deepEqual(split([one,three,{...three,id:'d'}],[two]).map(x=>x.id),['c']);
 assert.throws(()=>split([],[one,two]));
});

test('modes consider only original decorations on touched walls',()=>{
 const h={decor:{parts:[{wall:0,id:13},{wall:1,id:47},{wall:2,id:48},{wall:0,id:13}]}};
 assert.deepEqual(modes(h,[[3,0]]),[null]);
 assert.deepEqual(modes(h,[[0,0]]),[null,{walls:[0],boards:false,fold:false,spacing:true}]);
 const opts=modes(h,[[0,0],[1,1]]);
 assert.equal(opts.length,6);
 assert.deepEqual(opts.map(x=>x?.walls),[undefined,[1],[1],[0],[0,1],[0,1]]);
});
test('order validates scores and keeps menu order on ties',()=>{
 assert.deepEqual(ordering([1,4,1]),[1,0,2]);
 assert.deepEqual(ordering([]),[]);
 assert.throws(()=>ordering([0,Infinity]));
});
