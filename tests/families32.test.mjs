import test from 'node:test';
import assert from 'node:assert/strict';
import {fold,partition} from '../tools/hybrid/fresh/families32.mjs';
import {shapeKey} from '../tools/hybrid/fresh/wave32.mjs';

test('one plan per pair and one visit per card across folds',()=>{
 const rows=['bar','bay','court','cut','wing'].map(plan=>({style:4,floors:2,plan}));
 assert.deepEqual(rows.map(fold),[3,4,0,1,2]);
 assert.throws(()=>fold({...rows[0],plan:'new'}));
});

test('direct overlap including SVG, extra key and no chaining through excluded rows',()=>{
 const row=i=>({fold:i,shape:i,card:i,volume:i,svg:i,fine:i});
 const rows=[row(0),{...row(1),svg:0},{...row(2),shape:1},{...row(3),fine:0},
  {...row(4),volume:0},{...row(2),card:0},{...row(1),shape:0}];
 assert.deepEqual(partition(rows,0),['B','Q','A','A','Q','Q','Q']);
 assert.deepEqual(partition(rows,0,'fine'),['B','Q','A','Q','Q','Q','Q']);
});

test('coarse contour preserves reflections and merges near aspects only at the given precision',()=>{
 const rect=w=>[[0,0],[w,0],[w,1],[0,1]];
 const key=(w,n)=>shapeKey(rect(w),false,n);
 assert.notEqual(key(.61,100),key(.62,100));
 assert.equal(key(.61,20),key(.62,20));
 assert.equal(key(.61,20),shapeKey(rect(.61).map(([x,y])=>[y,-x]),false,20));
});
