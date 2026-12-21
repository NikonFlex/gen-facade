import {test,assert} from './gf21-fixtures.mjs';
import {search31} from '../tools/hybrid/fresh/synth/search31.mjs';
import {readFileSync} from 'node:fs';
import {project24} from '../tools/hybrid/fresh/synth/project24.mjs';
import {snapshot25} from '../tools/hybrid/fresh/synth/project25.mjs';
const catalog=process.env.GF24;
test('gf#853 · на одних и тех же заявках для всех методов повторяется фиксированный план',
 {skip:!catalog},async()=>{
 const load=name=>JSON.parse(readFileSync(catalog+'/'+name+'.json'));
 const lib={...load('catalog'),houses:load('houses').cards};
 const card=lib.houses.find(c=>c.id==='bar-2-1-8');
 const yard=project24(lib.houses,new URLSearchParams({house:card.id}));
 const base=snapshot25(card.input,yard,[.65,.3,1]),before=structuredClone(base);
 const run=()=>search31(lib,base,{style:8,mode:'fixed',seed:42,budget:24});
 const result=await run();
 assert.deepEqual(result,await run());
 assert.deepEqual(base,before);
 assert.equal(result.pool.length+result.rejected.length,24);
 assert.equal(result.methods.mmr.rows.length,5);
 for(const {rows} of Object.values(result.methods))for(const row of rows){
  assert.deepEqual(row.project.input.fixed,base.input.fixed);
  assert.ok(result.pool.some(r=>r.id===row.id));
 }
});
