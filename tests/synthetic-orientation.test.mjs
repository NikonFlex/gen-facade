import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {test} from 'node:test';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import assert from 'node:assert/strict';
const plot={front:180,bounds:[-4,-8,16,12],streets:{front:[0],right:[1]}};
const make=(p={},c={})=>geometryOnly(lib,{plan:'bar',width:12,depth:8,grade:0,deck:'none',plot:{...plot,...p},...c});
test('Угол улиц, север, второй фронт, переопределение роли и глухой торец',()=>{
 const h=make(),r=h.metrics.plot;
 assert.deepEqual(h.brief.roles.slice(0,2),['street','street']);
 assert.deepEqual(r.walls.map(w=>w.azimuth),[180,90,0,270]);
 assert.deepEqual(r.walls.map(w=>w.sector),['S','E','N','W']);
 const x=make({},{roles:['street','blank','garden','side']});
 assert.equal(x.metrics.plot.streets.right.windows,0);
 assert.equal(x.metrics.plot.streets.right.medianArea,null);
 assert.equal(x.metrics.plot.streets.right.run,16);
 assert.equal(x.metrics.plot.streets.right.perMetre,0);
 assert.equal(x.metrics.plot.decks[0].azimuth,180);
});
test('Скошенная грань в двух уличных группах учитывается один раз в итогах',()=>{
 const h=make({streets:{front:[0],right:[1,2],rear:[2,3]}},{plan:'cut'});
 const r=h.metrics.plot;
 assert.equal(r.public.windows+r.other.windows,h.metrics.windows);
 assert.equal(r.streets.rear.windows+r.streets.right.windows+r.streets.front.windows-r.walls[2].windows,r.public.windows);
 assert.ok(r.walls[2].azimuth>0&&r.walls[2].azimuth<90);
 assert.equal(r.walls[2].sector,'NE');
});
test('Усреднение площадей всех окон, а не медиан стен. Граница секторов и неизвестный север',()=>{
 const h=make({front:22.5});
 assert.equal(h.metrics.plot.walls[0].sector,'NE');
 const all=make({front:null}),r=all.metrics.plot;
 assert.equal(r.sectors.unknown.windows,all.metrics.windows);
 assert.equal(r.walls[0].azimuth,null);
 const areas=all.walls.flatMap(w=>w.openings.filter(o=>o.kind==='window').map(o=>o.width*(o.t-o.b))).sort((a,b)=>a-b);
 assert.equal(r.sectors.unknown.medianArea,(areas[Math.floor(areas.length/2)]+areas[Math.floor((areas.length-1)/2)])/2);
});
test('Согласованность с солнцем, шириной входа, границами участка и отступом лестницы',()=>{
 for(const bad of [{front:360},{streets:{front:[1]}},{streets:{front:[0],right:[3]}},{streets:{front:[0,0]}},
  {bounds:[0,-1,12,8]},{bounds:[0,-6,11,8]},{front:null,density:{S:2}},{density:{NE:-1}}])
  assert.throws(()=>make(bad),/Участок/);
 assert.throws(()=>make({front:90},{sunStudy:lib.shadeExample.sunStudy,canopy:true}),/Участок/);
 assert.throws(()=>make({bounds:[-4,-7,16,12]},{site:lib.siteExample.site}),/Участок/);
});
test('Азимут меняет плотность только по явной настройке. Закреплённые окна сохраняются',()=>{
 const h=make(),fixed=h.walls.map(w=>w.openings);
 const altered=make({density:{E:2.5}});
 assert.ok(altered.metrics.plot.walls[1].windows>h.metrics.plot.walls[1].windows);
 assert.deepEqual(make({front:90}).walls,h.walls);
 assert.deepEqual(make({front:90,density:{N:2.5}},{fixed}).walls,h.walls);
});
test('Крыло вычитается из длины по этажам, стены двора не становятся уличными',()=>{
 const wings=[{wall:1,from:1,to:7,depth:3,floors:1,roof:'flat',rise:0}];
 const h=make({streets:{front:[0],right:[1,5]}},{wings});
 assert.equal(h.metrics.plot.walls[1].run,10);
 assert.equal(h.metrics.plot.streets.right.run,16);
 const court=make({front:0},{plan:'court'}).metrics.plot;
 assert.equal(court.walls[1].sector,'W');
 assert.deepEqual(court.sectors.W.ids,[1,5]);
 assert.deepEqual(court.streets.right.ids,[1]);
 assert.throws(()=>make({streets:{front:[0],right:[5]}},{plan:'court'}),/Участок/);
 assert.equal(court.sectors.NW.present,null);
 assert.equal(court.sectors.NW.perMetre,null);
});
test('Разметка только передней улицы не меняет окна и генератор случайных чисел',()=>{
 for(let seed=0;seed<12;seed++){
  const h=make({streets:{front:[0]}},{seed});
  assert.deepEqual(h.walls,geometryOnly(lib,{...h.c,plot:null}).walls);
 }
});
test('Второй фронт до выбора глухой стены, без подмены ролей legacy',()=>{
 assert.throws(()=>make({},{composition:'legacy'}),/Участок/);
 for(const seed of [0,5])assert.deepEqual(make({},{seed,composition:'quiet'}).brief.roles,['street','street','garden','side']);
});
test('Веранда учитывает направления обеих стен',()=>{
 const h=make({front:180},lib.verandaExample);
 const d=h.metrics.plot.decks.at(-1);
 assert.equal(d.sector,'W');assert.equal(d.other.sector,'E');
});
