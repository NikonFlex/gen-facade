import test from 'node:test';
import assert from 'node:assert/strict';
import {cases,experiment,signature} from '../tools/hybrid/fresh/synth/capacity.mjs';

test('D99 · матрица заданий и невозможные условия',()=>{
 const rows=cases();
 assert.equal(rows.length,100);
 assert.equal(new Set(rows.map(r=>r.family+'/'+r.name)).size,100);
 for(const row of rows.filter(r=>r.name.startsWith('no-'))){
  const result=experiment(row,1);
  assert.equal(result.accepted,0);
  const expected=row.name==='no-gap'?'Окно слишком близко к входу':'Для балкона нужен второй этаж';
  assert.deepEqual(result.errors,{[expected]:4});
  assert.equal(Object.values(result.errors).reduce((a,b)=>a+b),4);
 }
});
test('D99 · миллиметры, порядок, границы стен, фиксированный повтор',()=>{
 const w={kind:'window',u:1,b:.5,t:2,width:1};
 const y={...w,u:4};
 assert.equal(signature([[w,y]]),signature([[y,{...w,u:1.0001}]]));
 assert.notEqual(signature([[w,y]]),signature([[w],[y]]));
 assert.notEqual(signature([[w]]),signature([[{...w,u:1.002}]]));
 const r=experiment(cases()[0],1);
 assert.equal(r.accepted,4);
 assert.equal(r.fixed,4);
 assert.ok(r.unique>=2);
});
test('D99 · одиночный сдвиг окна в fixed не устраняется новой раскладкой',async()=>{
 const {geometryOnly}=await import('../tools/hybrid/fresh/synth/core.mjs');
 const {default:lib}=await import('../tools/hybrid/fresh/synth/library.json',{with:{type:'json'}});
 const c=cases()[0].input;
 const fixed=geometryOnly(lib,c).walls.map(w=>w.openings);
 const copy=structuredClone(fixed);
 const win=copy[0].find(o=>o.kind==='window');
 win.u=.1;
 assert.throws(()=>geometryOnly(lib,{...c,fixed:copy}),/Отступ от угла/);
 assert.equal(win.u,.1);
 assert.deepEqual(geometryOnly(lib,{...c,fixed}).walls.map(w=>w.openings),fixed);
});
