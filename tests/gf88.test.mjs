import test from 'node:test';
import assert from 'node:assert/strict';
import {dataset,proposals,preview} from '../tools/hybrid/gf88/scan.mjs';
test('partition by actual outline before seeing outcomes',()=>{
 const rows=dataset();
 const keys=rows.map(x=>x.key);
 assert.equal(keys.length,new Set(keys).size);
 assert.ok(rows.some(x=>x.id==='441-h01'));
 assert.ok(rows.some(x=>x.id.startsWith('481-')));
});
test('menu preserves the plan and keys, deduplicates geometry, only analytic previews',()=>{
 const {project,widths}=dataset()[0];
 const copy=structuredClone(project);
 const menu=proposals(project,widths);
 assert.deepEqual(project,copy);
 assert.ok([8,1,7,5].every(n=>menu.has(n)));
 assert.equal(new Set([...menu.values()].map(p=>JSON.stringify(p))).size,menu.size);
 for(const [id,p] of menu){
  assert.deepEqual(p.input.rooms,project.input.rooms);
  assert.equal(p.input.roof,project.input.roof);
  assert.equal(p.yard.garden,'3');
  const features=preview(project,p,widths,id);
  assert.ok(Object.values(features).every(Number.isFinite));
  assert.ok(!['ok','reason','living','hash','a'].some(k=>k in features));
 }
});
test('the analytic screen has the same distances as 3.7',async()=>{
 const {lib}=await import('../tools/hybrid/gf88/scan.mjs');
 const {readFileSync}=await import('node:fs');
 const line=readFileSync('tools/hybrid/gf88/policy.py','utf8').match(/^LINTEL, PIER, CORNER = (.*)$/m);
 assert.deepEqual(line[1].split(',').map(Number),[lib.rules.lintel,lib.rules.pier,lib.rules.corner]);
});
