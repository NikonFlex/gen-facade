import test from 'node:test';
import assert from 'node:assert/strict';
import {schedule,begin,answer,validate,canonical,entries} from '../tools/hybrid/fresh/assignment.mjs';

const range=n=>Array.from({length:n},(_,i)=>i);
test('У каждого места четыре дома на режим, палитры и стороны сбалансированы',()=>{
 for(const slot of range(12)){
  const order=schedule(slot);
  const primary=order.filter(v=>v.type==='main');
  assert.equal(order.length,10);
  assert.equal(new Set(primary.map(v=>v.index)).size,8);
  for(const band of [0,1]){
   const rows=primary.filter(v=>v.index>>2===band);
   for(const prop of ['left','color'])assert.equal(rows.reduce((a,v)=>a+v[prop],0),2);
   assert.equal(new Set(rows.map(v=>v.left+2*v.color)).size,4);
  }
  const duplicate=order.find(v=>v.type==='reverse');
  const first=primary.find(v=>v.index===duplicate.index);
  assert.ok(order.indexOf(duplicate)-order.indexOf(first)>=4);
  assert.equal(first.left,1-duplicate.left);
  assert.equal(first.color,duplicate.color);
  assert.ok(!primary.some((v,i)=>i>0&&primary[i-1].index===v.index));
  const identical=order.find(v=>v.type==='same');
  assert.equal(identical.left,identical.right);
  assert.notEqual(identical.index,duplicate.index);
 }
 assert.throws(()=>schedule(12));
 assert.throws(()=>schedule(-1));
});
test('В каждой группе шесть мест, по три голоса на цвет и план, по три на сторону',()=>{
 for(const role of [0,1]){
  const slots=range(6).map(i=>i+role*6);
  for(const index of range(8)){
   const records=slots.map(s=>schedule(s).find(v=>v.index===index&&v.type==='main'));
   for(const prop of ['left','color'])assert.equal(records.reduce((a,v)=>a+v[prop],0),3);
   for(const color of [0,1]){
    assert.equal(new Set(records.slice(color*3,color*3+3).map(v=>v.color)).size,1);
    assert.equal(new Set(records.filter(v=>v.color===color).map(v=>v.left)).size,2);
   }
  }
  for(const i of [4,5,6,7]){
   const tests=slots.map(s=>entries(s).find(v=>v.index===i));
   assert.equal(tests.filter(v=>v.show).length,3);
  }
 }
});
const vote={pick:'right',left:false,right:true};
test('Повтор развёрнут по варианту, ответы неизменяемы, подмена порядка и лишние ответы отклонены',()=>{
 let state=begin(2,'abc','test');
 assert.throws(()=>answer(state,{...vote,left:null},185));
 for(let k=0;k<10;k++){
  const prev=state;
  state=answer(state,vote,190);
  assert.equal(prev.answers.length,k);
  assert.ok(validate(state,'abc'));
 }
 assert.ok(!validate(state,'def'));
 assert.throws(()=>answer(state,vote,190));
 assert.deepEqual(canonical({left:1,right:0},vote),{pick:0,ok:[true,false]});
 assert.deepEqual(canonical({left:0,right:1},{...vote,pick:'tie'}),{pick:'tie',ok:[false,true]});
 assert.throws(()=>canonical({left:0,right:0},vote));
 const forged=structuredClone(state);
 forged.answers[0].position++;
 assert.ok(!validate(forged,'abc'));
 assert.ok(!validate({...state,slot:9},'abc'));
});
test('Вариант подсказки и палитра внутри места не определяются этажностью',()=>{
 for(const slot of range(12)){
  const main=schedule(slot).filter(v=>v.type==='main');
  for(const band of [0,1]){
   for(const level of [0,1]){
    const rows=main.filter(v=>v.index>>2===band&&v.index%2===level);
    assert.equal(new Set(rows.map(v=>v.color)).size,2);
   }
  }
  for(const show of [true,false]){
   const choices=entries(slot).filter(v=>v.show===show).map(v=>v.index);
   assert.equal(new Set(choices.map(i=>i%2)).size,2);
   assert.equal(new Set(choices.map(i=>[4,7].includes(i))).size,2);
  }
 }
});

import {majority,compare,report,entryResults} from '../tools/hybrid/fresh/pair_report.mjs';
function scripted(slot,abstain=false){
 let state=begin(slot,'abc','local-'+slot);
 for(const t of schedule(slot)){
  const preferred=Number(slot>=6);
  state=answer(state,abstain?{pick:'skip',left:null,right:null}:{
   pick:t.type==='same'?'tie':t.left===preferred?'left':'right',left:true,right:true},150);
 }
 return state;
}
test('Нет большинства, ничья, пропуск, пустой знаменатель различаются',()=>{
 assert.equal(majority([0,1,'tie']),'split');
 assert.equal(majority(['tie',1,'tie']),'tie');
 assert.equal(majority([0,0,'skip']),'missing');
 assert.equal(majority([1,1]),'missing');
 assert.equal(majority([0,1,1]),0+1);
 assert.deepEqual(compare([['tie',1],[0,'split'],[1,'missing']]),{
  pairs:3,complete:2,directed:0,opposite:0,amongComplete:0,amongDirected:null});
});
test('Обе группы одобряют оба, выбирают противоположные. Повтор и контроль не голосуют',()=>{
 const states=range(12).map(i=>scripted(i));
 const result=report(states,'abc');
 assert.equal(result.cells.length,32);
 assert.ok(result.cells.every(c=>c.ok[0]===3&&c.ok[1]===3&&c.pick.length===3&&c.agree===1));
 assert.equal(result.groups.opposite,16);
 assert.equal(result.groups.amongComplete,1);
 assert.equal(result.byMode[0].groups.opposite,8);
 assert.ok(result.palette.every(p=>p.complete===8&&!p.opposite));
 assert.ok(result.checks.every(c=>c.repeat===true&&c.equal===true));
 const partial=report([scripted(0,true)],'abc');
 assert.equal(partial.groups.amongComplete,null);
 assert.throws(()=>report([states[0],states[0]],'abc'));
 assert.throws(()=>report([{...states[0],id:'demo-a'}],'abc'));
 assert.throws(()=>report([states[0]],'wrong'));
});
test('У входа отдельный ключ и явные пропуски',()=>{
 let state=begin(0,'abc','local-1','entry');
 for(const t of entries(0))state=answer(state,{pick:t.show?0:'skip'},150);
 const truth={sha256:'abc',entries:[0,0,0,0,1,2,2,1]};
 const deck={cases:range(8).map(()=>({plan:[[[1,1,'door'],[2,1,'door']]]}))};
 const result=entryResults([state],truth,deck);
 assert.equal(result.length,4);
 assert.equal(result.filter(v=>v.correct===null).length,2);
 assert.equal(result.filter(v=>v.correct===true).length,1);
 assert.throws(()=>entryResults([state],{...truth,sha256:'wrong'},deck));
});
test('В ротации каждый план проверяется обоими типами контроля один или два раза',()=>{
 for(const type of ['same','reverse']){
  const counts=range(8).map(()=>0);
  for(const s of range(12))counts[schedule(s).find(t=>t.type===type).index]++;
  assert.equal(Math.max(...counts),2);
  assert.equal(Math.min(...counts),1);
 }
});
test('Внутри тройки два против одного дают ровно треть совпавших пар',()=>{
 const changed=scripted(1);
 for(const a of changed.answers)if(a.trial.type==='main'){
  a.pick=a.pick==='left'?'right':'left';a[a.pick]=false;
 }
 const result=report([scripted(0),changed,scripted(2)],'abc');
 assert.equal(result.votes.filter(v=>v.conflict).length,8);
 assert.equal(result.cells.filter(c=>c.agree===1/3).length,8);
 assert.equal(result.checks[1].repeat,false);
});

import {front,plans,sheet} from '../tools/hybrid/fresh/pair_views.mjs';
test('В срезе восточная ось идёт вверх. На нейтральном виде вход не отмечен',()=>{
 const c={size:[8100,5700,3200,1750],plan:[[],[[2000,1100,'window']],[],[]]};
 const contour=plans(c,250);
 assert.ok(contour.includes('translate(7850 5700) rotate(-90)'));
 assert.ok(contour.includes('x="1450"'));
 const colors={wall:'cream',door:'brown',window:'blue',accent:'coral',roof:'grey'};
 const v={rows:[[[1200,1000,0,2100,'door'],[6450,1000,0,2100,'door']],[],[],[]]};
 assert.ok(!front({...c,...v},colors).includes('coral'));
 const marked={...v,zone:[1200,1800,2700]};
 assert.ok(front({...c,...marked},colors).includes('coral'));
 const whole=sheet({...c,variants:[marked]},0,colors);
 assert.equal(whole.match(/<svg /g).length,4);
 assert.doesNotMatch(whole,/undefined|NaN|entry|zone/);
});
test('Контроли разнесены и чередуются по порядку',()=>{
 const first=new Set();
 for(const slot of range(12)){
  const order=schedule(slot);
  const a=order.findIndex(v=>v.type==='same'),b=order.findIndex(v=>v.type==='reverse');
  first.add(a<b);assert.ok(Math.abs(a-b)>1);
 }
 assert.equal(first.size,2);
});
test('Различаются пропуски, прерванные сессии, отсутствие места и противоречия',()=>{
 const partial=scripted(0,true);
 partial.answers.splice(2);
 const other=scripted(1);
 other.answers[0][other.answers[0].pick]=false;
 const prior=scripted(2);prior.prior=true;
 const r=report([partial,other,prior],'abc');
 assert.deepEqual(r.incomplete,[0]);
 assert.deepEqual(r.exposed,[2]);
 assert.equal(r.cells.reduce((a,x)=>a+x.skip,0),2);
 assert.equal(r.cells.reduce((a,x)=>a+x.absent,0),78);
 assert.equal(r.conflicts,1);
 assert.equal(r.cells.filter(c=>c.conflicts).length,1);
});
