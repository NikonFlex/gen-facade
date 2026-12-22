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

test('Резерв последней попытки срабатывает после трёх нулей без подсказки из четвёртой',async()=>{
 const {reserve,describeEvidence}=await import('../tools/hybrid/gf83/report.mjs');
 const start={...trials[0],label:'Исходник'};
 const h={project:{input:{finish:'entry'}},trials:[start,trials[2],trials[2],trials[2],trials[3],
  {...trials[1],label:'Дерево как второе покрытие'}]};
 const steps=[1,2,4,5].map((action,i)=>({trial:i+1,action}));
 const result=reserve(h,steps,5);
 assert.equal(result.at(-1).s,50);
 assert.equal(steps[3].trial,4);
 assert.equal(reserve(h,[steps[3],...steps.slice(0,3)],5).at(-1).s,100);
 assert.match(describeEvidence({lost:[128],note:'пропал код'}),/вентиляционные выходы/i);
});

test('Отдельное действие для дома с поясом выбирается по исходной отделке',async()=>{
 const {singleEntry}=await import('../tools/hybrid/gf83/report.mjs');
 const h={project:{input:{finish:'base'}},trials:[
  trials[0],{label:'Привязка дерева ко входу',s:50},{label:'Вставка с сохранением пояса',s:null}]};
 assert.equal(singleEntry(h,false),1);
 assert.equal(singleEntry(h,true),2);
});
