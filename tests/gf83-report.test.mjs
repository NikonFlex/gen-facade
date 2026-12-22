import {test} from 'node:test';
import assert from 'node:assert/strict';
import {summarize,trajectory} from '../tools/hybrid/gf83/report.mjs';

const trials=[
 {ok:true,s:0,a:100,fields:[],exception:'none'},
 {ok:true,s:50,a:100,fields:['wood'],exception:'none'},
 {ok:false,s:null,a:null,fields:['roof'],exception:'none',reason:'outlets',issues:['Выпуски']},
 {ok:true,s:100,a:83,fields:['roof','wood'],exception:'flow'},
 {ok:true,s:100,a:100,fields:['roof','wood','colors'],exception:'flow',paint:9},
];
const picks={strict:1,flow:3,trim:3,color:4};
test('Сводка различает усиление допуска и локальную перекраску',()=>{
 const summary=summarize([{trials,picks}]);
 assert.equal(summary.strict.full,0);
 assert.equal(summary.flow.full,1);
 assert.equal(summary.trim.a,83);
 assert.equal(summary.color.a,100);
 assert.throws(()=>summarize([{trials,picks:{...picks,color:2}}]));
});
test('Четыре разные попытки, откат при отказе и вклад последней роли',()=>{
 const steps=[1,2,3,4].map((action,i)=>({trial:[1,2,0,3][i],action}));
 const menu=[...trials.slice(0,4),{...trials[4],paint:undefined}];
 const valid=steps.map(s=>({...s,trial:s.action}));
 assert.deepEqual(trajectory(menu,valid).map(x=>x.s),[50,50,100,100]);
 assert.throws(()=>trajectory(menu,steps));
 assert.throws(()=>trajectory(menu,[...valid.slice(0,3),valid[0]]));
});
