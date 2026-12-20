import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly, roofAt} from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const create=options=>geometryOnly(lib,options);
test('D41–44 · независимость раскладки от цвета и масштаба материала',()=>{
 const a=create(),b=create({theme:2,material:'brick'});
 assert.deepEqual(a.walls,b.walls);
 assert.deepEqual(a,create());
 assert.notDeepEqual(a.walls,create({seed:200}).walls);
 for(const profile of Object.keys(lib.profiles)){
  const h=create({profile});
  assert.equal(h.walls[0].openings.find(o=>o.kind==='window').panes,lib.profiles[profile].panes);
 }
});
test('D45–51 · стыки, скаты, высоты, уклон',()=>{
 for(const plan of Object.keys(lib.plans))for(const roof of Object.keys(lib.roofs)){
  if(roof==="hip"&&["wing","bay","court"].includes(plan)){
   assert.throws(()=>create({plan,roof}),/выпуклого/);continue;
  }
  const h=create({plan,roof,grade:12});
  h.walls.forEach((w,i)=>{
   const next=h.walls[(i+1)%h.walls.length];
   assert.deepEqual(w.end,next.start);
   assert.equal(w.ground[1],next.ground[0]);
   assert.equal(w.top.at(-1)[1],next.top[0][1]);
   assert.equal(roofAt(h.planes,...w.start),w.top[0][1]);
   for(const o of w.openings)assert.ok(o.t<h.eaves);
  });
 }
});
test('D52–58 · фиксированные проёмы, запрет конфликтов',()=>{
 const a=create(),fixed=a.walls.map(w=>w.openings);
 const b=create({fixed,seed:77,profile:'wide'});
 assert.deepEqual(b.walls,a.walls);
 const bad=structuredClone(fixed);
 bad[0].push(bad[0][0]);
 assert.throws(()=>create({fixed:bad}),/простен/);
 assert.throws(()=>create({floors:1,deck:'both'}),/балкон/i);
 assert.throws(()=>create({fixed:[]}),/стен/);
 assert.throws(()=>create({seed:NaN}));
 assert.throws(()=>create({typo:'x'}));
});
test('D59–65 · новый план без изменения ядра, отказ для самопересечения',()=>{
 const cfg=structuredClone(lib);
 cfg.plans.extra={name:'Трапеция',points:[[0,0],[1,0],[.7,1],[.1,1]]};
 const h=geometryOnly(cfg,{plan:'extra'});
 assert.equal(h.walls.length,4);
 cfg.plans.extra.points=[[0,0],[1,0],[0,1],[1,.8]];
 assert.throws(()=>geometryOnly(cfg,{plan:'extra'}));
});
test('Neon · встречный склон, острый угол, дверь в воздух, смещение и перепутанный обход',()=>{
 assert.throws(()=>create({grade:-12,depth:10,base:.3}),/цокол/);
 const fixed=create().walls.map(w=>w.openings);
 const entry=fixed[0].find(o=>o.kind==='entry');
 entry.b=.4;
 assert.throws(()=>create({fixed}),/площадк/);
 entry.b=0;
 fixed[0][0].u=.1;
 assert.throws(()=>create({fixed}),/угла/);
 const cfg=structuredClone(lib);
 cfg.plans.cut.points.reverse();
 assert.throws(()=>geometryOnly(cfg),/Первое ребро/);
});
test('Neon · высота вальмы на треугольнике и узкой трапеции',()=>{
 for(const x of [0,.15]){
  const cfg=structuredClone(lib);
  cfg.plans.cut.points=x?[[0,0],[1,0],[x,1],[0,1]]:[[0,0],[1,0],[0,1]];
  const h=geometryOnly(cfg,{roof:'hip'});
  let high=0;
  for(let i=0;i<=200;i++)for(let j=0;j<=200;j++)high=Math.max(high,roofAt(h.planes,i*h.c.width/200,j*h.c.depth/200));
  assert.ok(high<=h.eaves+h.c.rise+1e-6&&high>h.eaves+h.c.rise-.06);
 }
});
test('Neon · щель во дворе, неверные створки',()=>{
 const cfg=structuredClone(lib);
 cfg.plans.slot={points:[[0,0],[1,0],[1,1],[.54,1],[.54,.2],[.46,.2],[.46,1],[0,1]]};
 assert.throws(()=>geometryOnly(cfg,{plan:'slot',width:10}),/зазор/);
 const fixed=create().walls.map(w=>w.openings);
 fixed[0].find(o=>o.kind==='entry').panes=3;
 assert.throws(()=>create({fixed}),/створк/);
});
