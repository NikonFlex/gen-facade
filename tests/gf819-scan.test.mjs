import test from 'node:test';
import assert from 'node:assert/strict';
import {score,options,grade} from '../tools/hybrid/gf819/scan.mjs';
test('only visible matching finishes and measurable window borders count',()=>{
 const f={material:'plaster',main:'#f2f2ee',trim:'#242629',mainShare:.5,contrast:.25};
 assert.equal(score('plaster',f).s,100);
 assert.equal(score('plaster',{...f,mainShare:0}).s,30);
 assert.equal(score('plaster',{...f,mainShare:.25}).s,65);
 assert.equal(score('plaster',{...f,contrast:null}).s,70);
 assert.equal(score('plaster',{...f,main:'#212121'}).s,30);
 assert.equal(score('plaster',{...f,contrast:.249}).s,85);
 assert.equal(score('brick',{...f,material:'brick',main:'#7c352b',trim:'#ffffff'}).s,100);
 assert.equal(score('wood',{...f,material:'wood',main:'#a57343',trim:'#ffffff'}).s,100);
});
test('reduction requires a single existing belt and no manually drawn bands',()=>{
 assert.equal(options({finish:'plain'}).length,6);
 assert.equal(options({finish:'base'}).length,12);
 assert(!options({finish:'base',bands:[{}]}).some(o=>o.reduce));
});
test('no new architectural failures even for a higher aggregate',()=>{
 const initial=[false,false,null,true];
 assert(grade(initial,[true,true,null,false]));
 assert(grade(initial,[true,true,false,true]));
 assert(!grade(initial,[true,true,null,true]));
});
