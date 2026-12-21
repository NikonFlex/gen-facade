import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {search31} from './synth/search31.mjs';
import {project24} from './synth/project24.mjs';
import {snapshot25} from './synth/project25.mjs';

// Additional diagnostic only. The main paired experiment stays on one rectangle.
const [catalog,series]=process.argv.slice(2);
const lib={...JSON.parse(readFileSync(catalog)),houses:JSON.parse(readFileSync(series)).cards};
const report=[];
for(const card of lib.houses.filter(c=>c.locked&&c.style===8)){
 const yard=project24(lib.houses,new URLSearchParams({house:card.id}));
 const base=snapshot25(card.input,yard,[.65,.3,1],true);
 const {pool,methods,rejected}=await search31(lib,base,{mode:'fixed',style:8,seed:42,budget:24});
 for(const row of pool)assert.deepEqual(row.project.input.fixed,base.input.fixed);
 report.push({id:card.id,accepted:pool.length,missing:methods.mmr.missing,
  errors:[...new Set(rejected.map(r=>r.reason))]});
}
assert.equal(report.length,10);
console.log(JSON.stringify(report,null,2));
