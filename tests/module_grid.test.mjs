import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import test from 'node:test';
import {blocks,metric} from '../tools/hybrid/fresh/module_grid.mjs';
const d=JSON.parse(readFileSync('docs/hybrid/ramirans.json'));
test('42 участка по периметру, геометрия без наложений и пропусков осей',()=>{
 const cells=blocks(d);
 assert.equal(cells.length,42);
 assert.equal(cells.filter(c=>c.type==='gap').length,19);
 assert.equal(new Set(cells.map(c=>c.pos.join(','))).size,42);
 assert.deepEqual(cells.find(c=>c.id==='left0').pos,[0,2.5]);
 assert.deepEqual(cells.find(c=>c.id==='top17').pos,[17.5,3]);
 for(const c of cells){
  assert(c.rect.every(Number.isFinite));
  assert(c.rect[2]>0&&c.rect[3]>0);
 }
});
test('Не выдавать относительную схему за размеры и не терять участок',()=>{
 assert.equal(metric(d,'none').unit,'шага');
 assert.equal(metric(d,'standard').area.toFixed(2),'83.03');
 assert.equal(metric(d,'nominal').area.toFixed(2),'130.00');
 const bad=structuredClone(d);
 bad.plan.right.types.pop();
 assert.throws(()=>blocks(bad));
});
