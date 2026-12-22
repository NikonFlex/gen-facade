import test from 'node:test';
import assert from 'node:assert/strict';
import {enlarge, roofOptions} from '../tools/hybrid/gf86/expand.mjs';

test('lift affects living room windows alone and leaves source intact',()=>{
 const win={kind:'window',u:1,width:1,t:2,b:.5};
 const input={fixed:[[win,{...win,kind:'entry'},{...win,u:4}]],level:3,
  rooms:[{wall:0,from:0,to:2,floor:1,use:'living'},{wall:0,from:3,to:5,floor:1,use:'bedroom'}]};
 const p={input,yard:{garden:'0'}};
 const a=enlarge(p,20,10);
 assert.equal(a.input.fixed[0][0].t,2.2);
 assert.equal(a.input.fixed[0][0].width,1.1);
 assert.deepEqual(a.input.fixed[0].slice(1),input.fixed[0].slice(1));
 assert.equal(win.t,2);
 assert.equal(a.yard.garden,'3');
});
test('shed base must change type',()=>{
 for(const item of roofOptions('shed'))assert.notEqual(item.roof,'shed');
 assert.ok(roofOptions('hip').some(o=>o.side==='right'));
});

import {decide, keep, intent} from '../tools/hybrid/gf86/policy.mjs';

test('negative and distracting clauses do not redirect the repair',()=>{
 assert.equal(intent('Крыша хороша, перекрасьте дом в шведский красный',0),1);
 assert.equal(intent('Японский сад уже есть, нужна новая скатная крыша',2),0);
 assert.equal(intent('Не нужна красная краска. Хочу японский сад и больше света',1),2);
 assert.equal(intent('Дом по вкусу',2),2);
});
test('preserve earned points, never accept a rejected option, prefer the belt',()=>{
 const row=(s,a,belt,parts)=>({ok:true,s,a,facts:{belt},points:parts,fields:1});
 const rows=[row(0,100,true,[0,0]),row(50,90,false,[50,0]),row(50,50,true,[50,0]),
  row(70,100,true,[0,70]),{ok:false}];
 assert.equal(keep(rows,[1,2,3,4]),2);
 assert.equal(keep(rows,[1,2],false),1);
});
test('reassignment costs one attempt, never inspects an untried score',()=>{
 const row={ok:true,facts:{belt:true},points:[0,0],fields:0,s:0,a:90};
 const rows=Array(7).fill(row);
 Object.defineProperty(rows,3,{get(){throw Error('lookahead')}});
 const r=decide([rows,rows,rows],{g:0,idx:1},2,false);
 assert.deepEqual(r.steps,[[0,1],[2,1],[2,2],[2,4]]);
 assert.equal(r.pick,0);
});

import {summarize,compare} from '../tools/hybrid/gf86/report.mjs';
test('report counts real losses separately even when total satisfaction improves',()=>{
 const a={s:50,a:60,actual:[50,0],correct:false,hash:'a',added:[]};
 const b={s:70,a:60,actual:[0,70],correct:true,hash:'b',added:[]};
 const rows=[{runs:{a,b}},{runs:{a:b,b}}];
 assert.equal(compare(rows,'a','b').lostParts,1);
 assert.equal(summarize(rows,'b').correct,2);
});

import {improves} from '../tools/hybrid/gf86/repair.mjs';
test('do not trade away a goal or create a warning when fixing colour',()=>{
 const old={points:[50,50],a:70,rules:[{pass:true},{pass:false}]};
 const next={...old,a:80,ok:true,facts:{belt:true}};
 assert.ok(improves(old,next));
 assert.ok(!improves(old,{...next,points:[50,0]}));
 assert.ok(!improves(old,{...next,rules:[{pass:false},{pass:true}]}));
 assert.ok(!improves(old,{...next,ok:false}));
});

import {roofLock, reroute, ensureLocked} from '../tools/hybrid/gf86/locks.mjs';
test('explicit roof lock precedes every attempt and is checked on the actual project',()=>{
 for(const t of ['Не меняйте крышу','Кровля остаётся','Крышу не трогать','Оставьте кровлю как есть',
  'Форму крыши не менять', 'Сохраните крышу','Крыша хороша','Кровля остаётся прежней']) {
  assert.ok(roofLock(t),t);
  assert.equal(reroute(t+' и перекрасьте дом в Falu Red'),null,t);
  assert.equal(reroute(t+' и перекрасьте дом в Falu Red, у входа дерево'),1,t);
 }
 assert.equal(reroute('Не трогайте крышу. Добавьте света и японский сад.'),2);
 assert.equal(reroute('Не трогайте крышу.'),null);
 assert.equal(reroute('Не меняйте крышу. Хочу другую скатную кровлю и Falu Red.'),null);
 assert.ok(!roofLock('Не меняйте цвет. Поменяйте форму крыши.'));
 assert.ok(!roofLock('Смените крышу, оставьте цвет стен.'));
 const input={roof:'shed',rise:1},project={input};
 const t={ok:true,facts:{roofChanged:false},patch:{input:{set:{rise:1.6},del:[]}}};
 assert.throws(()=>ensureLocked(project,t));
 assert.throws(()=>ensureLocked(project,{...t,patch:{},facts:{roofChanged:true}}));
 ensureLocked(project,{...t,patch:{}});
});
