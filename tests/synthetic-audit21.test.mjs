import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import * as core from '../tools/hybrid/fresh/synth/core.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {audit, attempts, intersections, mirror, parseOptions} from '../tools/hybrid/fresh/synth/audit21.mjs';

const baseline={...core,lib};
function withDecor(change=()=>{}){
 return {...baseline,geometryOnly(lib,{decor,...input}){
  if(decor?.required.includes(5))throw new core.Constraint('Деталь 5 обязательна и запрещена');
  const h=core.geometryOnly(lib,input);
  if(decor){
   h.decor={parts:[part(0)],log:decor.items.map(id=>({id,wall:0,status:id===5?'applied':'skip',reason:'test'}))};
   change(h,input);
  }
  return h;
 }};
}
function part(x){
 return {id:5,wall:0,points:[[x,0],[x+.2,0],[x+.2,1],[x,1]],z:0,depth:.1,color:'#222222',key:'p'};
}
test('10 000 неизменных входов, 100 заданий, отложенные вне малой серии',()=>{
 const counts=new Map();
 const common=createHash('sha256'),decorated=common.copy();
 let n=0;
 for(const {number,family,name,input,decor} of attempts()){
  assert.equal(number,++n);
  assert.ok(!('decor' in input));
  assert.equal(input.seed,4001+79*Math.floor((n-1)/400));
  if(number<=80)assert.ok(!['stepBack','notch'].includes(family));
  const key=family+'/'+name;
  counts.set(key,(counts.get(key)??0)+1);
  assert.equal(decor.required.includes(5),name==='conflict');
  common.update(JSON.stringify(input)+'\n');
  decorated.update(JSON.stringify({...input,decor})+'\n');
 }
 assert.equal(n,10000);
 assert.equal(counts.size,100);
 assert.deepEqual([...new Set(counts.values())],[100]);
 assert.equal(common.digest('hex'),'9e027d5e28ddedc3cb20e08007c26fb7dcf6de11db1cfa5fcf1cd636a5ac56d7');
 assert.equal(decorated.digest('hex'),'7414e18122f6820b77dc2c9aebe9aaf4adb708616b816bdd3a5bd5abeb9f31da');
});
test('CLI проверяет границы, уникальность и полный набор до запуска',()=>{
 assert.deepEqual(parseOptions(['--ids','5,183','--limit','10','--baseline','old.mjs']),
  {ids:[5,183],limit:10,baseline:'old.mjs'});
 for(const ids of ['0','5,5','184','1.2','5,'])assert.throws(()=>parseOptions(['--ids',ids]));
 for(const n of ['0','-1','1.5','10001'])assert.throws(()=>parseOptions(['--limit',n]));
 assert.throws(()=>parseOptions(['--typo','1']));
});
test('первые отказы, fixed, keep, каталог и повторы имеют независимые знаменатели',async()=>{
 const seen=[];
 const a={...baseline,geometryOnly(lib,input){
  assert.ok(!('decor' in input));
  seen.push(input.seed);
  return core.geometryOnly(lib,input);
 }};
 const r=await audit(a,withDecor(),{limit:10});
 assert.equal(r.complete,false);
 assert.equal(r.failures,0);
 assert.equal(r.attempts,10);
 assert.equal(r.A.accepted,8);
 assert.equal(r.B.accepted,8);
 assert.equal(r.C.accepted,7);
 assert.deepEqual(r.C.reasons['Деталь 5 обязательна и запрещена'],[8]);
 assert.deepEqual(r.A.reasons['Окно слишком близко к входу'],[10]);
 assert.equal(seen.length,10+20+8);
 assert.equal(r.C.fixed.checked,7);
 assert.equal(r.C.keep.checked,6);
 assert.equal(r.C.repeat.checked,10);
 assert.equal(r.C.mirror.openings.passed,1);
 assert.equal(r.C.mirror.parts.passed,0);
 assert.equal(r.catalog.ids[5].houses,7);
 assert.equal(r.catalog.ids[9].skip,7);
 assert.equal(r.catalog.covered,1);
 assert.equal(r.catalog.total,183);
 assert.equal(r.catalog.checked,7);
 assert.equal(r.catalog.ids[9].houses,0);
 assert.equal(r.catalog.ids[5].loggedHouses,7);
 assert.equal(r.C.diversity.checked,7);
 assert.equal(r.C.diversity.duplicates,0);
 assert.equal(r.A.time.count,10);
 assert.equal(r.B.commonTime.count,7);
 assert.equal(r.C.groups['bar/base'].geometry,1);
 assert.equal(r.C.groups['bar/base'].appearance,1);
 assert.equal(r.A.inputs,r.B.inputs);
 assert.notEqual(r.B.inputs,r.C.inputs);
 assert.equal(r.C.inputs,(await audit(a,withDecor(),{limit:10})).C.inputs);
});
test('сдвиг keep без потери окон и неповторимый журнал видны',async()=>{
 let sequence=0;
 const r=await audit(baseline,withDecor((h,c)=>{
  h.decor.log[0].reason=String(sequence++);
  if(c.keep?.length)h.walls[0].openings[1].u+=.05;
 }),{limit:2});
 assert.ok(r.failures>0);
 assert.equal(r.C.repeat.passed,0);
 assert.equal(r.C.keep.passed,2);
 assert.deepEqual(r.failedAttempts,[1,2]);
 assert.deepEqual(r.BC.geometry.failed,[2]);
});
test('пустой журнал не подтверждает построенную деталь',async()=>{
 const r=await audit(baseline,withDecor(h=>{h.decor.log=[]}),{limit:1});
 assert.equal(r.catalog.covered,1);
 assert.equal(r.catalog.applied,0);
 assert.deepEqual(r.catalog.trace.failed,[1]);
 assert.ok(r.failures>0);
});
test('ошибка с верным текстом не Constraint, простой отказ не заменяется',async()=>{
 const bad={...baseline,geometryOnly(lib,c){
  if(c.decor)throw new Error('Деталь 5 обязательна и запрещена');
  throw new core.Constraint('другая причина');
 }};
 const r=await audit(baseline,bad,{limit:8});
 assert.equal(r.C.errors,8);
 assert.equal(r.C.expected.passed,0);
 assert.equal(r.B.rejected,8);
 assert.equal(r.AB.outcome.passed,0);
 assert.equal(r.C.fixed.checked,0);
 assert.equal(r.C.time.count,8);
});
test('касание, пересечение и отражение многоугольников',()=>{
 const opening={kind:'window',u:.7,width:1,b:0,t:1};
 const wall={index:0,openings:[opening,{...opening,u:1.6}]};
 const h={walls:[wall],decor:{parts:[part(0),part(.1),{...part(.1),z:1}]}};
 const m=intersections(h);
 assert.deepEqual(m.openings,{pairs:1,hits:1});
 assert.deepEqual(m.projected,{pairs:6,hits:2});
 assert.deepEqual(m.boxes,{pairs:3,hits:1});
 assert.deepEqual(mirror(h,true),mirror({walls:[{openings:wall.openings.map(o=>({...o,u:16-o.u}))}],
  decor:{parts:h.decor.parts.map(p=>({...p,points:p.points.map(([x,y])=>[16-x,y]).reverse()}))}},false));
});
test('остановка сохраняет завершённые номера и их исходные отказы',async()=>{
 const controller=new AbortController();
 let calls=0;
 const stop={...baseline,geometryOnly(lib,input){
  if(++calls===31)controller.abort();
  throw new core.Constraint('контроль');
 }};
 const r=await audit(stop,stop,{limit:3,signal:controller.signal});
 assert.equal(r.interrupted,true);
 assert.equal(r.complete,false);
 assert.equal(r.attempts,1);
 for(const mode of ['A','B','C'])assert.deepEqual(r[mode].reasons['контроль'],[1]);
 assert.equal(r.calls,36);
});
