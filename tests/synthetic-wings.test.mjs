import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly,roofAt,sheet} from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const side={wall:1,from:1,to:7,depth:4,floors:1,roof:'flat',rise:0};
const rear={...side,wall:2,from:3,to:9};
const build=(wings=[side],opts={})=>geometryOnly(lib,{plan:'bar',wings,...opts});
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-7,a+' vs '+b);
const lock=h=>h.walls.map(w=>w.openings);
test('Этажные контуры, наружные площади и оси над плоской крышей',()=>{
 const h=build(),base=build([]);
 assert.equal(h.walls.length,7);
 assert.deepEqual(h.blocks[0].pts,[[12,1],[16,1],[16,7],[12,7]]);
 assert.deepEqual(h.storeys.map(s=>s.area),[120,96]);
 close(h.metrics.wallArea,base.metrics.wallArea+8*h.c.level);
 close(h.metrics.walls[1].levels[0].run,2);
 close(h.metrics.walls[1].levels[0].longestBlank,1);
 assert.ok(h.walls[1].openings.length>0);
 assert.ok(h.walls[1].openings.every(o=>o.b>=h.c.level));
 assert.equal(h.metrics.walls[4].levels.length,1);
 assert.deepEqual(build([side],{fixed:lock(h)}).walls,h.walls);
 const fixed=structuredClone(lock(h));
 fixed[1].push({kind:'window',u:4,b:1,t:2,width:1,panes:1});
 assert.throws(()=>build([side],{fixed}),/примыкан|крыл/i);
});
test('Конёк попадает внутрь окна за краем оси, fixed не чинится',()=>{
 const h=build(),fixed=lock(h);
 const wing={...side,roof:'gable',rise:1.6};
 fixed[1]=[{kind:'window',u:2.9,b:4.5,t:5.7,width:2.4,panes:2}];
 assert.throws(()=>build([wing],{fixed}),/крыл|примыкан/i);
 fixed[1][0].b=5;
 assert.deepEqual(build([wing],{fixed}).walls[1].openings,fixed[1]);
});
test('Несколько крыльев, переменный рельеф, независимые скаты и уровни',()=>{
 for(const roof of ['flat','shed','gable','hip']){
  const wing={...rear,roof,rise:roof==='flat'?0:1.1,floors:2};
  const h=build([side,wing],{floors:3,grade:12});
  assert.deepEqual(h.storeys.map(s=>s.area),[144,120,96]);
  const b=h.blocks[1];
  close(roofAt(b.planes,6,8),6.4+(['shed','gable'].includes(roof)?1.1:0));
  close(h.walls[8].ground[0],-.45-12*.12);
  assert.ok(h.walls.slice(4,7).every(w=>w.openings.every(o=>o.t<3.2)));
  assert.equal(h.metrics.blocks[1].walls.length,3);
  assert.deepEqual(build([side,wing],{floors:3,grade:12,fixed:lock(h),roles:h.brief.roles}).metrics,h.metrics);
 }
});
test('Невозможные стыки, выход за границы и земля выше основания',()=>{
 for(const z of [{wall:0},{from:0},{wall:9},{floors:2},{depth:-1},{floor:2},{roof:'bad'},{to:9},{from:4,to:4}]){
  assert.throws(()=>build([{...side,...z}]));
 }
 assert.throws(()=>build([side,side]));
 assert.throws(()=>build([rear],{grade:-3.5,base:.45}),/земл|цокол/i);
 assert.throws(()=>build([side],{rooms:[{wall:4,from:0,to:3,use:'living',floor:2}]}));
 assert.throws(()=>build([side],{rooms:[{wall:1,from:0,to:3,use:'living',floor:1}]}));
 assert.throws(()=>build([side],{composition:'legacy'}));
});
test('Скошенная грань, отдельный фронтон и развёртка',()=>{
 const h=build([{...side,wall:2,from:.6,to:3.3,roof:'gable',rise:.9}],{plan:'cut',roof:'flat'});
 close(h.storeys[0].area-h.storeys[1].area,10.8);
 close(h.composition.walls[7].gable.u,1.35);
 h.material={};h.colors={};
 assert.match(sheet(h),/Крыло 1/);
});
test('Частичное сохранение · вне примыкания, при подборе стекла и при конфликте',()=>{
 const old=build([]);
 const keep=old.walls.filter(w=>w.index!==1).map(w=>({wall:w.index,openings:w.openings}));
 const h=build([side],{keep,seed:10,profile:'band'});
 for(const item of keep)assert.deepEqual(h.walls[item.wall].openings,item.openings);
 const bad={wall:1,openings:[{kind:'window',u:4,b:1,t:2,width:1,panes:2}]};
 assert.throws(()=>build([side],{keep:[bad]}),/примыкан/i);
 assert.throws(()=>build([side],{keep:[keep[0],keep[0]]}));
 assert.throws(()=>build([side],{keep,fixed:lock(h)}));
 assert.throws(()=>build([side],{keep:[{wall:100,openings:[]}]}));
 const room=lib.roomExample,base=geometryOnly(lib,room);
 const pinned=structuredClone(base.walls[0].openings);
 const changed=structuredClone(room);
 changed.rooms[0].glassTarget=.12;
 const next=geometryOnly(lib,{...changed,keep:[{wall:0,openings:pinned}]});
 assert.deepEqual(next.walls[0].openings,base.walls[0].openings);
 assert.deepEqual(pinned,base.walls[0].openings);
});
test('Верхний этаж · отрезок над скатом учитывается по доступной длине',()=>{
 const steep={...side,roof:'gable',rise:2.5};
 const h=build([steep]),row=h.metrics.walls[1].levels[1];
 close(row.wallArea,18.1);
 assert.ok(row.longestBlank<2&&row.run<4);
 const rooms=[{wall:1,floor:2,from:1,to:7,use:'living',floorArea:20,glassTarget:.2,optional:true}];
 assert.throws(()=>build([{...side,roof:'shed',rise:1.5}],{rooms}),/площадь зоны/);
});
test('Смешанная серия включает крылья и воспроизводится по seed',async()=>{
 const {sample}=await import('../tools/hybrid/fresh/synth/core.mjs');
 const catalog={...lib,materials:{slats:{}},themes:[{colors:{main:"#ffffff",trim:"#333333",roof:"#545454",accent:"#888888"}}]};
 const seeds=Array.from({length:32},(_,i)=>i);
 const sizes=seeds.map(seed=>sample(catalog,seed).house.blocks.length);
 assert.ok(sizes.includes(1)&&sizes.includes(0));
 const seed=sizes.indexOf(1);
 assert.deepEqual(sample(catalog,seed),sample(catalog,seed));
});
test('Вальма уходит вверх от стыка и может перекрыть полосу перед низким окном',()=>{
 const fixed=lock(build());
 fixed[1]=[{kind:'window',u:4,b:3.58,t:5.7,width:1.2,panes:2}];
 const hip={...side,roof:'hip',rise:1.6};
 assert.throws(()=>build([hip],{fixed}),/примыкан|крыл/i);
 fixed[1][0].b=4.2;
 assert.deepEqual(build([hip],{fixed}).walls[1].openings,fixed[1]);
});
test('Высокое окно над скатом · длина по фактической отметке в комнате, keep и fixed',()=>{
 const wings=[{...side,roof:'shed',rise:1.1}];
 const rooms=[{wall:1,floor:2,from:1,to:7,use:'bath'}];
 const h=build(wings,{rooms});
 for(const x of [h,build(wings,{fixed:lock(h)}),build(wings,{keep:[{wall:1,openings:h.walls[1].openings}]})]){
  const row=x.metrics.walls[1].levels[1];
  close(row.run,8);
  assert.ok(row.longestBlank>=h.metrics.rooms[0].zones[0].longestBlank);
 }
 assert.throws(()=>build(wings,{order:'entry',keep:[{wall:0,openings:[]}]}),/вход/i);
});
