import {test} from 'node:test';
import assert from 'node:assert/strict';
import {restrained,axes,overlap,inputFor,score,pick,checkFixed} from '../tools/hybrid/fresh/bench22/bench.mjs';
test('Фиксация и оси',()=>{
 const fixed=inputFor(0,1,0).fixed;
 assert.deepEqual(axes(fixed[0]),[1,1]);
 const copy=structuredClone(fixed);
 checkFixed(fixed,copy);
 copy[0][4].u+=.001;
 assert.throws(()=>checkFixed(fixed,copy));
 copy[0][4].u+=.099;
 assert.deepEqual(axes(copy[0]),[2/3,.5]);
 assert.equal(overlap(copy[0]),0);
 copy[0][4].u=copy[0][5].u;
 assert.equal(overlap(copy[0]),1);
});
test('Отказ, равенство и потеря покрытия',()=>{
 assert.equal(pick([null,null],score),-1);
 const a={coverage:1,vertical:0,regular:0},b={coverage:.5,vertical:1,regular:1};
 assert.equal(pick([null,a,b,b],score),2);
 assert.equal(pick([null,a,b,b],r=>r.coverage),1);
});
test('Ограниченный отбор не жертвует деталями и не добавляет окна или конфликты',()=>{
 const first={windows:12,ids:[11,39],coverage:1,vertical:0,regular:0,conflicts:1};
 const grid={...first,vertical:1,regular:1};
 const pool=[first,{...grid,windows:23},{...grid,ids:[11]},{...grid,conflicts:2},grid];
 assert.equal(restrained(pool),4);
 assert.equal(restrained(pool.slice(0,4)),0);
 assert.equal(restrained([null]),-1);
});
