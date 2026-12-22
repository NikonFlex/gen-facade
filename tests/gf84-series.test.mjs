import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
test('Контроль измеряется заново, локальный оттенок и вентиляция проверяются отдельно',()=>{
 const code=`
 import {runHouse,lib} from './tools/hybrid/gf84/run.mjs';
 const h=runHouse(lib,'471-h11');
 const {trials,picks}=h;
 const a=trials[picks.prior],b=trials[picks.tint];
 console.log(JSON.stringify([a.s,a.a,b.s,b.a,b.evidence.tint?.ok]));
 `;
 const out=spawnSync(process.execPath,['--input-type=module','-e',code],{encoding:'utf8'});
 assert.equal(out.status,0,out.stderr);
 const [s,a,x,y,tint]=JSON.parse(out.stdout);
 assert.ok(s===100&&s===x&&y>a&&tint);
});
