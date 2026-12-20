import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly,sample,sheet} from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const rear={wall:2,floor:1,u:6,span:4,projection:2,cover:true};
const side={...rear,wall:1,floor:2,u:4,cover:false};
const make=(decks,opts={})=>geometryOnly(lib,{plan:'bar',deck:'none',decks,...opts});
const close=(actual,expected)=>assert.ok(Math.abs(actual-expected)<1e-7);
const lock=h=>h.walls.map(w=>w.openings);
test('Выход на террасу, навес, боковой балкон и привязка комнаты',()=>{
 const rooms=[{wall:2,floor:1,id:'зал',from:0,to:12,use:'living'}];
 const h=make([rear,side],{canopy:true,rooms});
 assert.equal(h.decks.length,3);
 assert.equal(h.metrics.decks[1].room,'зал');
 assert.equal(h.metrics.decks[1].area,8);
 assert.equal(h.metrics.decks[1].coveredArea,8);
 assert.equal(h.metrics.decks[2].coveredArea,0);
 assert.equal(h.metrics.rooms[0].exitGlass,h.metrics.walls[2].exitGlass);
 assert.equal(h.walls[1].openings.find(o=>o.kind==='exit').b,3.2);
 const terrace=h.platforms.find(p=>p.deck===1&&p.part==='slab');
 assert.deepEqual(terrace.center,[6,-.08,-9]);
 const balcony=h.platforms.find(p=>p.deck===2&&p.part==='slab');
 close(balcony.angle,Math.PI/2);
 close(balcony.center[0],13);close(balcony.center[2],-4);
 assert.ok(h.platforms.some(p=>p.deck===0&&p.part==='cover'));
 h.material={};h.colors={};
 assert.match(sheet(h),/data-deck="2"/);
});
test('Два настила одной стены, сохранение fixed и keep, выход без настила',()=>{
 const decks=[{...rear,u:3},{...rear,u:9}];
 const h=make(decks);
 const fixed=lock(h);
 assert.equal(fixed[2].filter(o=>o.kind==='exit').length,2);
 assert.deepEqual(make(decks,{fixed}).walls,h.walls);
 assert.deepEqual(make(decks,{keep:[{wall:2,openings:fixed[2]}]}).walls[2],h.walls[2]);
 assert.throws(()=>make([],{fixed}),/площадк|выход/i);
 fixed[2]=fixed[2].filter(o=>o.kind!=='exit'||o.u===3);
 assert.throws(()=>make(decks,{fixed}),/выход/i);
});
test('Конфликт площадок, навеса и входного балкона',()=>{
 assert.throws(()=>make([side,side]),/площадк/i);
 assert.throws(()=>make([],{deck:'both',canopy:true}),/навес/i);
 assert.throws(()=>make([rear,{...rear,floor:2}]),/навес/i);
 const [,,upper]=make([{...rear,cover:false},{...rear,floor:2}]).metrics.decks;
 assert.equal(upper.floor,2);
 assert.throws(()=>make([{...side,u:1}]));
 assert.throws(()=>make([{...side,floor:3}]));
 assert.throws(()=>make([{...rear,cover:'no'}]));
 assert.throws(()=>make([side],{composition:'legacy'}));
});
test('Рельеф за стеной, внутренний угол и примыкание крыла',()=>{
 assert.throws(()=>make([rear],{grade:-4,base:.5}),/грунт|земл|склон/i);
 const wing={wall:1,from:1,to:7,depth:3,floors:1,roof:'flat',rise:0};
 assert.throws(()=>make([{...side,floor:1}],{wings:[wing]}),/крыл|площадк/i);
 const h=make([{...rear,wall:5,u:3}],{wings:[wing]});
 assert.equal(h.walls[5].openings.filter(o=>o.kind==='exit').length,1);
 assert.throws(()=>make([{...rear,wall:2,u:6,span:3}],{plan:'wing'}),/площадк|стен/i);
});
test('Поворот на скошенной стене и четыре отметки опор',()=>{
 const h=make([{...rear,u:1.95,span:2.5}],{plan:'cut',grade:14});
 const post=h.platforms.filter(p=>p.deck===1&&p.part==='support');
 assert.equal(post.length,4);
 for(const p of post){
  close(p.center[1]-p.size[1]/2,-.45+p.center[2]*.14);
  close(p.center[1]+p.size[1]/2,-h.r.slab);
 }
 assert.equal(new Set(post.map(p=>p.size[1])).size,4);
});
test('Встречные балконы двора, ограждение у соседнего окна и глухая стена',()=>{
 const inner={...side,wall:3,u:2.16,span:2.8,projection:2.5};
 assert.throws(()=>make([inner,{...inner,wall:5}],{plan:'court'}),/площадки пересекаются/i);
 const decks=[{...side,wall:4,u:2.4,span:4,projection:2.5,cover:true}];
 const h=make(decks,{plan:'court'});
 const fixed=lock(h);
 fixed[3]=lock(make([],{plan:'court'}))[3];
 assert.throws(()=>make(decks,{plan:'court',fixed}),/соседним проёмом/i);
 assert.throws(()=>make([side],{roles:['street','blank','garden','side']}),/глух/i);
});
test('Верх окна под навесом, высокое крыло и балкон',()=>{
 const fixed=lock(make([{...rear,span:8,cover:false}]));
 const win=fixed[2].find(o=>o.kind==='window'&&o.b<3.2);
 Object.assign(win,{u:3.3,width:1,t:2.85});
 fixed[2]=[win,...fixed[2].filter(o=>o.kind==='exit')];
 assert.throws(()=>make([{...rear,span:8}],{fixed}),/навес/i);
 const wing={wall:1,from:1,to:7,depth:3,floors:1,roof:'hip',rise:1.55};
 assert.throws(()=>make([side],{wings:[wing]}),/крыл|площадк/i);
});
test('Пакетная выборка даёт дополнительные выходы, воспроизводимые по seed',()=>{
 const catalog={...lib,themes:[{colors:{main:"#ffffff",trim:"#333333",roof:"#545454",accent:"#888888"}}],materials:{slats:{}}};
 const houses=Array.from({length:24},(_,i)=>sample(catalog,i).house);
 const h=houses.find(h=>h.c.decks.length>0);
 assert.ok(h);
 assert.deepEqual(h,sample(catalog,h.c.seed).house);
});
test('Примыкание ограждения оставляет простенок у низкого окна',()=>{
 const h=geometryOnly(lib,lib.deckExample);
 for(const d of h.decks.filter(d=>!d.original)){
  const row=h.walls[d.wall].openings.filter(o=>o.b>=d.base&&o.b<=d.base+h.r.rail);
  for(const sign of [-1,1])for(const o of row){
   assert.ok(Math.abs(o.u-d.u-sign*d.span/2)-o.width/2>=.10-1e-8);
  }
 }
 const fixed=lock(make([side]));
 fixed[1]=[...fixed[1].filter(o=>o.kind==='exit'),{u:2,width:1,panes:1,kind:'window',b:3.6,t:5.7}];
 assert.throws(()=>make([side],{fixed}),/огражден/i);
});
test('Верхние настилы закрывают часть нижнего без двойного счёта',()=>{
 const first={...rear,u:5,span:6,projection:3,cover:false};
 const second={...first,u:4,span:4,projection:2,floor:2};
 const third={...first,u:6,span:4,projection:1.5,floor:3};
 const h=make([first,second,third],{floors:3});
 close(h.metrics.decks[1].coveredArea,11);
 close(h.metrics.decks[2].coveredArea,3);
 close(h.metrics.decks[3].coveredArea,0);
});
test('Четыре нижних угла каждой опоры касаются наклонного участка',()=>{
 const h=make([{...rear,u:1.95,span:2.5}],{plan:'cut',grade:14});
 for(const p of h.platforms.filter(p=>p.part==='support')){
  assert.equal(p.feet.length,4);
  for(const [x,y,z] of p.feet){
   assert.ok(Number.isFinite(x));
   close(y,-.45+z*.14);
  }
 }
});
test('Входной балкон также оставляет место для ограждений',()=>{
 const h=make([],{deck:'both',span:6});
 for(const o of h.walls[0].openings.filter(o=>o.b>=3.2))for(const x of [3,9]){
  assert.ok(Math.abs(o.u-x)>=o.width/2+.1-1e-8);
 }
 const fixed=lock(h);
 fixed[0]=[...fixed[0].filter(o=>o.kind!=='window'),{kind:'window',u:3,b:3.58,t:5.75,width:1.6,panes:2}];
 assert.throws(()=>make([],{deck:'both',span:6,fixed}),/огражден/i);
});
test('Встречные настилы на разных уровнях перекрываются в плане',()=>{
 const decks=[{...rear,wall:3,u:2.16,span:2.2,projection:2.6,cover:false}];
 decks.push({...decks[0],wall:5,floor:2});
 const h=make(decks,{plan:'court',profile:'band'});
 close(h.metrics.decks[1].coveredArea,.88);
});
test('Выход в кладовую требует явного разрешения в каталоге',()=>{
 const d={...side,floor:1,u:2,span:2.4};
 assert.throws(()=>make([d],{rooms:[{wall:1,floor:1,from:0,to:4,use:'storage'}]}),/выход/i);
});
