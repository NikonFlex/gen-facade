import {test,assert} from './gf21-fixtures.mjs';
import {rank31,distance31} from '../tools/hybrid/fresh/synth/rank31.mjs';

function item(id,signature,shape,score){
 return {id,signature,features:[shape],applied:[1],score,rules:1-score};
}
const pool=[item(0,'a','bar',1),item(1,'b','bar',.99),item(2,'c','cut',.95),item(3,'a','bar',.3)];
test('gf#853 · три разных объёма, дефицит двух, повтор без изменения кандидатов',()=>{
 const copy=structuredClone(pool);
 for(const method of ['random','rules','score','mmr']){
  const run=()=>rank31(pool,method,{seed:31});
  const result=run();
  assert.equal(result.missing,2);
  assert.equal(new Set(result.rows.map(r=>r.signature)).size,3);
  assert.deepEqual(result,run());
 }
 assert.deepEqual(pool,copy);
});
test('gf#853 · MMR при λ=1 даёт те же ID, разнообразие меняет вторую позицию',()=>{
 const ids=(method,lambda)=>rank31(pool,method,{seed:31,lambda}).rows.map(r=>r.id);
 assert.deepEqual(ids('score'),[0,1,2]);
 assert.deepEqual(ids('mmr',1),ids('score'));
 assert.deepEqual(ids('mmr'),[0,2,1]);
 assert.equal(ids('rules')[0],3);
 assert.equal(distance31(pool[0],pool[3]),0);
 assert.equal(rank31([], 'mmr').missing,5);
});

test('gf#853 · на витрине сохраняется редкий плоский вариант, в эксперименте прежние результаты',async()=>{
 const {exhibit31}=await import('../tools/hybrid/fresh/synth/rank31.mjs');
 const many=Array.from({length:7},(_,i)=>({...item(i,String(i),'bar',1-i/10),
  project:{input:{roof:i===6?'flat':'gable'}},hits:i?[1]:[]}));
 const result=exhibit31(many);
 assert.equal(result.rows.length,5);
 assert.ok(result.rows.some(r=>r.id===6));
 assert.ok(!result.rows.some(r=>r.id===0));
 assert.deepEqual(rank31(many,'mmr').rows.map(r=>r.id),[0,1,2,3,4]);
});
