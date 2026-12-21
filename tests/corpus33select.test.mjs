import test from 'node:test';
import assert from 'node:assert/strict';
import {select} from '../tools/hybrid/fresh/corpus33/select.mjs';

const config={styles:[1],quota:1,seed:33100,budget:40};
function row(id,floors,extra={}){
 return {id,floors,style:1,signature:id,score:1,applied:[10],hits:[10],rules:1,balance:1,outlets:1,
  plan:'bar',roof:'gable',material:'brick',garden:'forest',plot:0,grade:0,neighbours:0,
  top:[[0,2],[4,4]],features:[floors],...extra};
}

test('четыре способа воспроизводимы, объёмы уникальны, B–D соблюдают квоты по профилям',()=>{
 const styles=[1,2],options={...config,styles,quota:2};
 const pool=styles.flatMap(style=>[1,2,3].flatMap(floors=>Array.from({length:6},(_,i)=>
  row([style,floors,i].join('-'),floors,{style,signature:i?'v'+[style,floors,i]:'shared'}))));
 const {rows,report}=select(pool,options);
 assert.deepEqual(select(pool.toReversed(),options).report,report);
 assert.notDeepEqual(select(pool,{...options,seed:333}).report.A.ids,report.A.ids);
 for(const key of ['A','B','C','D']){
  const chosen=report[key].ids.map(id=>pool.find(r=>r.id===id));
  assert.equal(chosen.length,8);
  assert.equal(new Set(chosen.map(r=>r.signature)).size,8);
  assert.ok(chosen.every(r=>r.floors<3));
  if(key!=='A')for(const s of styles)for(const f of [1,2])
   assert.equal(chosen.filter(r=>r.style===s&&r.floors===f).length,2);
 }
 assert.deepEqual(rows.map(r=>r.id),report.D.ids);
 assert.ok(rows.every(r=>pool.includes(r)));
});

test('четыре объёма, другая отделка и третий этаж не закрывают квоту 5',()=>{
 const pool=Array.from({length:6},(_,i)=>row('x'+i,1))
  .concat(Array.from({length:4},(_,i)=>row('y'+i,2)),row('z',2,{signature:'y0',material:'wood'}),row('w',3));
 assert.throws(()=>select(pool,{...config,quota:5}),/style=1.*floors=2/);
 assert.throws(()=>select([row('a',1),row('b',2,{signature:'a'})],config),/style=1.*floors=2/);
});

test('новая комбинация меняет выбор D при одинаковых частотах отдельных признаков',()=>{
 const pool=[row('a',1),row('b',2,{plan:'bay',roof:'flat'}),row('c',1,{score:.91}),
  row('d',1,{plan:'bay',score:.72}),row('e',2,{plan:'bay',roof:'flat',score:0})];
 const {report}=select(pool,{...config,quota:2});
 assert.deepEqual(report.C.ids,['a','b','c','e']);
 assert.deepEqual(report.D.ids,['a','b','d','e']);
 assert.equal(report.C.pairs['plan×roof'].unique,2);
 assert.equal(report.D.pairs['plan×roof'].unique,3);
 assert.equal(report.D.pairs['style×plan'].unique,2);
});

test('энтропия в битах, частоты применённых деталей и расстояния внутри профиля',()=>{
 const {D}=select([row('a',1),row('b',2,{applied:[10,11],top:[[0,4],[4,2]]})],config).report;
 assert.equal(D.fields.floors.entropy,1);
 assert.equal(D.fields.plan.entropy,0);
 assert.deepEqual(D.fields.applied.counts,{10:2,11:1});
 assert.ok(Math.abs(D.silhouette-2/7)<1e-10);
 assert.equal(D.distance,.75);
});
