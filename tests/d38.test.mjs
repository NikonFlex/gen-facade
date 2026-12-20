import test from 'node:test';
import assert from 'node:assert/strict';
import {plans, decide, cases, oracle} from '../tools/hybrid/fresh/d38.mjs';

test('Граница ниши, касание и пересечение',()=>{
 const h=plans.find(p=>p.id==='recess');
 assert.equal(decide(h,'exit',3,1),'terrace');
 assert.equal(decide(h,'exit',4,1),'collision');
 assert.equal(decide(h,'window',3,1),'noExit');
});
test('Разное основание при одном выходе',()=>{
 const check=(id,d)=>decide(plans.find(h=>h.id===id),'exit',3,d);
 assert.equal(check('step',1),'roofDeck');
 assert.equal(check('step',2),'partial');
 assert.equal(check('bridge',1),'balcony');
});
test('Независимая сетка и повороты',()=>{
 const seen=new Set();
 for(const r of cases()){
  assert.equal(oracle(r),r.result);
  assert.equal(r.result,decide(plans.find(h=>h.id===r.id),r.kind,r.width,r.depth));
  seen.add([r.id,r.kind,r.turn,r.width,r.depth].join());
 }
 assert.equal(seen.size,6*2*4*3*2);
});

test('Запрос меняет выбор, неподходящие решения не подставляются',async()=>{
 const {choose}=await import('../tools/hybrid/fresh/d38.mjs');
 const rows=[...cases()].filter(r=>r.id==='step'&&!r.turn);
 assert.equal(choose(rows,'roofDeck','large').width,4);
 assert.equal(choose(rows,'roofDeck','small').width,2);
 assert.equal(choose(rows,'balcony','large'),null);
 assert.equal(choose(rows.filter(r=>r.kind==='window'),'roofDeck','large'),null);
});

test('Сдвиг сохраняет весь выход и даёт место у крыла',async()=>{
 const {shifted}=await import('../tools/hybrid/fresh/d38.mjs');
 const rows=[...shifted()];
 for(const r of rows){
  assert.ok(Math.abs(r.offset)+1<=r.width/2);
  assert.equal(oracle(r),r.result);
 }
 assert.ok(rows.some(r=>r.id==='L'&&r.width===4&&r.depth===2&&r.result==='terrace'));
 assert.ok(!rows.some(r=>r.id==='recess'&&r.width===4&&r.result==='terrace'));
});
