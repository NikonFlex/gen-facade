import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnostics} from '../tools/hybrid/gf85/quality.mjs';

const old=Array.from({length:6},(_,i)=>({label:'r'+i,pass:true}));
function fixture() {
 const windows=[1,3,5].map(u=>({kind:'window',u,b:1,t:2,width:1}));
 return {walls:[{length:6,openings:windows}],c:{roof:'shed',level:3,floors:1,finish:'entry'},
  planes:[[0,.2,3]],metrics:{finishes:{exposedMain:10,exposed:15,zones:[]}}};
}
test('Порог, пропуски и шесть новых диагностик',()=>{
 const h=fixture();
 assert.equal(diagnostics(old,h).a,100);
 assert.equal(diagnostics(old,h).rules.at(-1).pass,null);
 h.walls[0].openings[1].u=2;
 h.walls[0].openings[1].t=2.2;
 h.walls[0].openings.forEach(w=>w.width=.12);
 h.planes[0][1]=.05;
 h.metrics.finishes.exposedMain=4;
 const z={wall:0,from:1,to:2,bottom:0,top:3,material:'wood',color:'#abcdef',exposed:1};
 h.metrics.finishes.zones=[z,{...z,material:'stone',from:2,to:3}];
 h.walls[0].openings.push({kind:'entry',u:1.5});
 const r=diagnostics(old,h);
 assert.deepEqual(r.rules.slice(6).map(x=>x.pass),Array(6).fill(false));
 assert.equal(r.a,50);
 h.metrics.finishes.zones[1].color='#333333';
 assert.equal(diagnostics(old,h).rules.at(-1).pass,true);
 h.walls[0].openings.splice(0,2);
 assert.equal(diagnostics(old,h).rules[6].pass,null);
});
test('Кандидаты сохраняют дом, отказы и обратимые изменения',async()=>{
 const {computeHouse}=await import('../tools/hybrid/gf85/engine.mjs');
 const {applyPatch}=await import('../tools/hybrid/gf8/gallery/patch.mjs');
 const data=computeHouse('h01');
 assert.deepEqual(data.groups.map(xs=>xs.length),[7,6,7]);
 for(const rows of data.groups) for(const t of rows) {
  if(!t.ok){assert.ok(t.reason);assert.equal(t.patch,null);continue}
  const p=applyPatch(data.project,t.patch);
  assert.deepEqual(p.input.plan,data.project.input.plan);
  assert.equal(t.rules.length,12);
  assert.ok(t.hash && t.feedback);
 }
 assert.equal(data.groups[1][1].s,100);
 assert.ok(data.groups[2][5].facts.japanese);
});
test('Приоритет просьбы, откат, критика только четвёртой попытки',async()=>{
 const {pick,play,route,actual}=await import('../tools/hybrid/gf85/policy.mjs');
 const row=(s,a,hash)=>({ok:true,s,a,hash,fields:1,facts:{wood:s===100,red:false,covered:true,belt:true,contrast:true},signals:{checks:[0,0,0]}});
 const menu=[row(0,100,'b'),row(100,50,'x'),row(50,100,'y'),row(100,90,'z'),
   row(100,80,'w'),{ok:false,s:200},{ok:false}];
 assert.equal(pick(menu,[2,5,1]),1);
 assert.equal(pick(menu,[5,6]),0);
 assert.equal(route('Цвет как Falu Red'),1);
 assert.equal(route('Сделать участок как в Киото'),2);
 assert.equal(actual(menu[1],1,menu[0]),50);
 const history=play(menu,0,[1,2],null);
 const seen=[];
 const critic=play(menu,0,[1,2],t=>{seen.push(t.hash);return 0});
 assert.deepEqual(critic.steps.slice(0,3),history.steps.slice(0,3));
 assert.deepEqual(seen.sort(),['b','w']);
 assert.ok(!critic.steps.includes(0));
 assert.equal(new Set(critic.steps).size,4);
 assert.throws(()=>play(menu,0,[1,1],null));
});
test('Повтор обнаруживает подмену входного дома, хеша, решения и потерю причины',async()=>{
 const {validate}=await import('../tools/hybrid/gf85/audit.mjs');
 const row={label:'v',ok:true,patch:{},hash:'x',s:1,a:2};
 const rejected={ok:false,reason:'outlets',patch:null,label:'f'};
 const doc={id:'h01',project:{},groups:[[row,rejected]]};
 assert.equal(validate(doc,{},()=>({hash:'x',s:1,a:2,ok:true,patch:{}})),1);
 assert.throws(()=>validate(doc,{a:1},()=>row));
 assert.throws(()=>validate(doc,{},()=>({...row,hash:'y'})));
 assert.throws(()=>validate(doc,{},()=>({...row,ok:false})));
 assert.throws(()=>validate({...doc,groups:[[{...rejected,reason:''}]]},{},()=>row));
});
test('Разложение потерь не передаёт эталон политике',async()=>{
 const {compare,explain}=await import('../tools/hybrid/gf85/report.mjs');
 assert.equal(explain('Нет связного выпуска на стенах: 6')[0].id,'no-path');
 assert.equal(explain('чужой отказ')[0].id,'unknown');
 const data=compare([{runs:{a:{s:50,a:60,hash:'a',steps:[1,2]},b:{s:100,a:40,hash:'b',steps:[1,4]}}}], 'b','a');
 assert.equal(data.wins,1);
 assert.equal(data.deltaS,50);
 assert.equal(data.deltaA,-20);
 assert.equal(data.changed,1);
});
test('Замена шкалы сравнивается только на тех же вариантах с равным S',async()=>{
 const {scales}=await import('../tools/hybrid/gf85/report.mjs');
 const menu=[{s:0,a6:100,a:100,hash:'base',ok:true,fields:0},
  {s:100,a6:100,a:75,hash:'p1',ok:true,fields:1},
  {s:100,a6:83,a:90,hash:'p2',ok:true,fields:2},
  {s:50,a6:100,a:100,hash:'p3',ok:true,fields:2}];
 assert.deepEqual(scales(menu,[1,2,3]),{before:1,after:2,changed:true,gain:15});
 assert.equal(scales(menu,[1,3]).changed,false);
});
test('При равном S пояс защищён, при разном S приоритет у заказчика',async()=>{
 const {preserve}=await import('../tools/hybrid/gf85/policy.mjs');
 const row=(s,a,belt)=>({ok:true,s,a,fields:1,facts:{belt}});
 const menu=[row(0,100,true), row(100,70,true),row(100,85,false),{ok:false}];
 assert.equal(preserve(menu,[1,2,3]),1);
 menu[1].s=50;
 assert.equal(preserve(menu,[1,2,3]),2);
});
test('В галерее выбор сохранённого варианта отделён от контрфактического сравнения',async()=>{
 const {selection}=await import('../tools/hybrid/gf85/gallery/state85.mjs');
 const record={target:1,scales:{before:1,after:5},protectedPick:1,runs:{solo:{g:0,pick:3}}};
 assert.deepEqual(selection(record,'solo'),[0,3]);
 assert.deepEqual(selection(record,'six'),[1,1]);
 assert.deepEqual(selection(record,'twelve'),[1,5]);
 assert.deepEqual(selection(record,'keep'),[1,1]);
 assert.throws(()=>selection(record,'bad'));
});
test('Дополнительное меню не заменяет прошлое решение при меньшем S',async()=>{
 const {upgrade}=await import('../tools/hybrid/gf85/daylight.mjs');
 const row=(s,a)=>({ok:true,s,a,fields:1});
 assert.equal(upgrade(row(75,70),[row(70,100),{ok:false,s:100}]),0);
 assert.equal(upgrade(row(75,70),[row(80,60),row(80,90)]),2);
});
test('Нулевой сигнал отличает порядок попыток от вклада пикселей',async()=>{
 const {ablated}=await import('../tools/hybrid/gf85/effects.mjs');
 const menu=Array.from({length:7},(_,i)=>({ok:true,s:i*10,a:90,fields:1,hash:String(i)}));
 const r={id:'j',house:'h',runs:{visual:{g:0,steps:[1,2,4,5],hash:'5',delta:1,third:4}}};
 const out=ablated([r],{h:{groups:[menu]}});
 assert.equal(out.lastChanged,1);
 assert.deepEqual(out.differentProjects,['j']);
 assert.equal(out.positive,1);
});
