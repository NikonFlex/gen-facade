import test from 'node:test';
import assert from 'node:assert/strict';
import {matched,aggregate} from '../tools/hybrid/fresh/d36_external.mjs';

test('require identical axes and widths before measuring heights',()=>{
 const one={side:'N',level:0,windows:[{offset:1,width:1},{offset:4,width:1}]};
 const truth=one.windows.map((w,id)=>({...w,id,side:'N',level:0,sill:.5+id*.3,height:2-id*.3}));
 assert.equal(matched([one],truth)[0].mm25,'top');
 const altered=structuredClone(one);
 altered.windows[1].offset+=.05;
 assert.throws(()=>matched([altered],truth));
 assert.throws(()=>matched([one],truth.slice(1)));
});
test('both Lev buildings together weigh as much as KIT',()=>{
 const s=aggregate({kit:0,skr:60,lev2:90,lev3:150});
 assert.equal(s.families,60);
 assert.equal(s.projects,75);
});
