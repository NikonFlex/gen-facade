import {test} from 'node:test';
import assert from 'node:assert/strict';
import {play} from '../tools/hybrid/gf9/play.mjs';

const base={ok:true,lux:100,finish:{brick:0},a:80,outside:[],windows:0};
const job={material:'brick',goal:10,locked:false};
const win={...base,lux:110,finish:{brick:100},windows:2};

test('a refusal consumes a slot, 100% requires both parts',()=>{
 const rows=[{ok:false,reason:'x'},{...win,lux:108},win,null];
 const trace=play(base,job,[0,1,2,3],i=>rows[i]);
 assert.equal(trace.length,3);
 assert.equal(trace[0].reason,'x');
 assert.equal(trace.at(-1),win);
});

test('a changed outside room invalidates the locked trial',()=>{
 assert.throws(()=>play(base,{...job,locked:true},[0],()=>({...win,outside:['2-2']})));
});

test('no hidden fifth attempt',()=>{
 assert.throws(()=>play(base,job,[0,1,2,3,4],()=>base));
});
