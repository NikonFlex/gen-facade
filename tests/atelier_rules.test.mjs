import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {audit} from '../tools/hybrid/fresh/atelier_rules.mjs';

const rows=readFileSync('docs/hybrid/atelier.tsv','utf8').trim().split('\n');
import {execFileSync} from 'node:child_process';
const homes=JSON.parse(execFileSync('python3',['-c','from tools.hybrid.fresh.atelier import collection; import json; print(json.dumps(collection()))']));
test('one result per question, applicable denominators',()=>{
 assert.equal(rows.length,321);
 for(const h of homes){
   const results=audit(h,homes.filter(x=>x.plan===h.plan));
   assert.equal(Object.keys(results).length,12);
   assert.equal(results['01'][0]===null,h.levels===1);
   assert.equal(results['34'][0]===null,h.roof!=='gable');
   assert.equal(results['09'][0],true);
   assert.equal(results['77'][0],true);
   for(const [ok,detail] of Object.values(results)){
     assert.ok([true,false,null].includes(ok));
     assert.doesNotMatch(detail,/undefined|NaN|Infinity/);
   }
 }
});
test('changed edges, dimensions, role and shared brief',()=>{
 const h=structuredClone(homes.find(x=>x.levels===2));
 const siblings=homes.filter(x=>x.plan===h.plan);
 const run=()=>audit(h,siblings);
 assert.equal(run()['01'][0],true);
 assert.equal(run()['02'][0],true);
 assert.equal(run()['70'][0],true);
 const w=h.openings.find(x=>x.side==='E'&&x.level===1);
 w.x=.6; w.top-=.2;
 assert.equal(run()['01'][0],false);
 assert.equal(run()['02'][0],false);
 assert.equal(run()['70'][0],false);
 h.openings.find(x=>x.kind==='entry').kind='window';
 assert.equal(run()['09'][0],false);
 assert.equal(run()['77'][0],false);
});

test('original six references, including inapplicable and interpretive questions',async()=>{
 const {decisions}=await import('../tools/hybrid/fresh/atelier_rules.mjs');
 for(const h of homes){
   const cards=decisions(h);
   assert.equal(cards.map(x=>x.code).join(' '),['02 03 17 18 30 34','01 02 17 18 35 37','15 17 27 30 37 47','05 08 11 19 24 27'][h.style]);
   for(const c of cards)assert.doesNotMatch(c.text,/NaN|undefined|Infinity/);
   if(h.style===1)assert.equal(cards[0].kind==='Нет условия',h.levels===1);
 }
});
