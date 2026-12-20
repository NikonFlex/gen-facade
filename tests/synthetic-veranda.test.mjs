import {projected} from '../tools/hybrid/fresh/synth/veranda.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
const link={wall:3,across:5,u:2.1,floor:1,span:2.2,cover:true};
const rooms=[3,5,4].map((wall,i)=>({wall,id:['A','B','C'][i],floor:1,from:0,to:i===2?4.8:5.4,use:'living',optional:true}));
const build=(options={})=>geometryOnly(lib,{plan:'court',width:12,depth:10,deck:'none',grade:0,rooms,decks:[link],passages:[],...options});
const fixed=h=>structuredClone(h.walls.map(w=>w.openings));
test('Сквозной настил один, два выхода и два порога, без перил поперёк прохода',()=>{
 const h=build({sunStudy:{day:172,longitude:0,latitude:40,utc:0,front:0,step:.15,hours:[12],wall:5,deck:1,part:'cover'}});
 const d=h.metrics.decks[1];
 assert.equal(d.type,'veranda');
 assert.ok(Math.abs(d.projection-4.8)<1e-8&&Math.abs(d.other.door.u-3.3)<1e-8);
 assert.equal(h.platforms.filter(p=>p.deck===1&&p.part==='slab').length,1);
 assert.equal(h.platforms.filter(p=>p.deck===1&&p.part==='rail').length,2);
 assert.ok(Math.abs(h.metrics.shade.hours[0].decks[1].area-(d.area-2*.07*1.22))<1e-7);
 assert.deepEqual(fixed(build({fixed:fixed(h)})),fixed(h));
 const bad=fixed(h);
 bad[5].find(o=>o.kind==='exit').u=2;
 assert.throws(()=>build({fixed:bad}));
});
test('Разрыв, обход через комнату и неизвестный план различимы',()=>{
 const report=passages=>build({passages}).metrics.links[0];
 assert.equal(report([]).without,null);
 const loop=report([['A','C'],['B','C']]);
 assert.equal(loop.withDeck,1);
 assert.equal(loop.without,2);
 assert.equal(loop.inside,2);
 assert.equal(report(null).known,false);
 for(const passages of [[['A','A']],[['A','D']],[['A','B'],['B','A']]])
  assert.throws(()=>report(passages));
});
test('Две веранды между теми же комнатами сохраняют внешний путь',()=>{
 const h=build({depth:14,rooms:rooms.map(z=>z.wall===4?z:{...z,to:7.56}),decks:[2.3,5.26].map(u=>({...link,u,span:2}))});
 for(const r of h.metrics.links){assert.equal(r.without,1);assert.equal(r.inside,null)}
});
test('Отказ при невстречных стенах, недостающей комнате, конфликте настилов и склоне',()=>{
 for(const changes of [{across:4},{across:7},{across:3},{u:1},{floor:2},{projection:3}])
  assert.throws(()=>build({decks:[{...link,...changes}]}));
 assert.throws(()=>build({rooms:rooms.slice(0,1)}));
 assert.throws(()=>build({decks:[link,link]}));
 assert.throws(()=>build({grade:-15}));
});
test('Без разметки комнат настил доступен, обход неизвестен',()=>{
 const h=build({rooms:[],passages:null});
 assert.equal(h.metrics.links[0].known,false);
 assert.equal(h.metrics.links[0].inside,null);
});
test('Второй торец блокирует окно у боковых перил, короткий навес до него не доходит',()=>{
 const h=build({coverRatio:.5});
 const row=fixed(h);
 row[5]=row[5].filter(o=>o.kind==='exit');
 row[5].push({kind:'window',width:.6,panes:1,u:2,b:.6,t:2.5});
 assert.throws(()=>build({fixed:row,coverRatio:.5}),/Ограждение/);
 Object.assign(row[5][1],{b:1.55,t:2.86});
 assert.throws(()=>build({fixed:row}),/Навес/);
 assert.equal(build({fixed:row,coverRatio:.5}).walls[5].openings.length,2);
});
test('Веранда между пристройками проверяет высоту обеих стен и меняет направление проекции',()=>{
 const wings=[2,6].map(wall=>({wall,from:.5,to:4.3,depth:6,floors:1,roof:'flat',rise:0}));
 const deck={wall:10,u:3,span:2.4,floor:1,across:11,cover:true};
 const c={width:16,depth:14,wings,rooms:[],passages:null,coverRatio:.5,decks:[deck]};
 const h=build(c);
 const depth=i=>projected(h,h.walls[i]).find(p=>p.part==='cover').local[2];
 assert.ok(Math.abs(depth(10)-1.85)<1e-8&&Math.abs(depth(11)-5.55)<1e-8);
 assert.throws(()=>build({...c,floors:3,wings:[{...wings[0],floors:2},wings[1]],decks:[{...deck,floor:2}]}),/Нет этажа/);
});
test('Балкон над дальней частью веранды не касается короткого навеса',()=>{
 const decks=[link,{wall:5,floor:2,u:3.3,span:2.2,projection:2}];
 const h=build({decks,coverRatio:.5});
 assert.ok(Math.abs(h.metrics.decks[1].coveredArea-2.2*4.4)<1e-8);
 assert.throws(()=>build({decks,coverRatio:.75}),/Навес под/);
});
