import {test} from 'node:test';
import assert from 'node:assert/strict';
import {validate} from '../tools/hybrid/gf832/base.mjs';
test('all earlier and new outlines must be disjoint even for houses without variants',()=>{
 const old=[{key:'a',id:'1'}], fresh=[{key:'b',id:'2'}];
 assert.equal(validate(old,fresh),fresh);
 assert.throws(()=>validate(old,[{key:'a',id:'2'}]));
 assert.throws(()=>validate(old,fresh.concat(fresh)));
});
