import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {solar,blockHit} from '../tools/hybrid/fresh/synth/shade.mjs';
const catalog=new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url);
const lib=JSON.parse(readFileSync(catalog,'utf8'));
const spec={latitude:45,longitude:0,utc:0,day:80,hours:[0,9,12,15],front:180,wall:0,deck:0,part:'cover',step:.15};
const make=(c={},s={})=>geometryOnly(lib,{plan:'bar',width:12,depth:8,deck:'terrace',span:8,canopy:true,...c,sunStudy:{...spec,...s}});
const near=(x,y,tol=1e-7)=>assert.ok(Math.abs(x-y)<tol,x+' ≠ '+y);
test('Утро с востока, вечер с запада, полдень у равноденствия и поворот дома',()=>{
 const [night,am,noon,pm]=spec.hours.map(t=>solar(spec,t));
 assert.ok(night.altitude<0&&am.dir[0]>.6&&pm.dir[0]<-.6);
 near(noon.altitude,45,.4);
 assert.ok(noon.dir[2]>.69);
 near(solar({...spec,front:90},9).dir[2],am.dir[0]);
 near(solar({...spec,longitude:45,utc:3},9).altitude,am.altitude,.1);
});
test('Восходящий луч может встретить скат за низким карнизом',()=>{
 const b={pts:[[0,0],[4,0],[4,4],[0,4]],planes:[[0,1,3],[0,-1,7]]};
 assert.ok(blockHit(b,[1,3.2,1],[0,.25,-1]));
 assert.ok(!blockHit(b,[1,3.2,1],[0,.7,-1]));
 assert.ok(!blockHit(b,[1,1,0],[0,.5,1]));
});
test('Одинаковые окна, частичное покрытие и отдельный контроль без навеса',()=>{
 const h=make(),fixed=h.walls.map(w=>w.openings);
 const half=make({fixed,coverRatio:.5});
 const plain=geometryOnly(lib,{...h.c,fixed,canopy:false,sunStudy:{...spec,part:'none'}});
 const [night,,a]=h.metrics.shade.hours,b=half.metrics.shade.hours[2],c=plain.metrics.shade.hours[2];
 near(half.metrics.decks[0].coveredArea,7.2);
 near(half.platforms.find(p=>p.part==='cover').size[2],.9);
 near(a.glass.without,c.glass.shade);
 near(a.glass.area,h.metrics.walls[0].glassArea);
 assert.ok(a.glass.delta>b.glass.delta&&b.glass.delta>=0);
 near(a.decks[0].delta,0); // At 45° the cover is too high to shade the deck itself.
 const noon=coverRatio=>make({fixed,coverRatio},{day:172}).metrics.shade.hours[2];
 assert.ok(noon(1).decks[0].delta>noon(.5).decks[0].delta);
 near(c.decks[0].shade,a.decks[0].shade);
 near(c.decks[0].shade,0);
 assert.equal(night.glass.shade,null);assert.equal(night.glass.delta,0);
 const back=make({},{front:0}).metrics.shade.hours[2];
 assert.equal(back.glass.state,'back');assert.equal(back.glass.delta,0);
});
test('Встроенный балкон снимается вместе со стойками, без площадки в точке удаления нет пары',()=>{
 const h=make({deck:'both',canopy:false},{deck:1,part:'balcony',day:172});
 const a=h.metrics.shade.hours[2];
 assert.ok(a.glass.delta>0&&a.decks[0].delta>0);
 assert.equal(a.decks[1].without,null);
 const fixed=h.walls.map(w=>w.openings.filter(o=>o.kind!=='exit'));
 const b=make({fixed,canopy:false},{part:'none',day:172}).metrics.shade.hours[2];
 near(a.glass.without,b.glass.shade);
 assert.ok(a.exit.area>0);
 assert.equal(a.detachedExit.area,a.exit.area);
});
test('Зона на настиле, недопустимые параметры и пустая стена',()=>{
 const seat={deck:0,from:1,to:2,near:.2,far:1};
 near(make({},{seat}).metrics.shade.hours[2].seat.area,.8);
 for(const s of [{seat:{...seat,far:5}},{hours:[]},{hours:[12,12]},{day:366},{step:0},{wall:-1},{front:380},{deck:1},{part:'x'},{utc:null}])
  assert.throws(()=>make({},s),/Тень/);
 const blank=make({roles:['street','blank','garden','side']},{wall:1});
 assert.equal(blank.metrics.shade.hours[1].glass.state,'empty');
});
test('Крылья двора скрывают скат и настил утром, полдень даёт ненулевую добавку',()=>{
 const deck={wall:4,floor:1,u:3.2,span:4.2,projection:2,cover:true};
 const h=make({plan:'court',width:16,depth:10,deck:'none',canopy:false,grid:'fan',decks:[deck]},
  {deck:1,wall:4,front:0,hours:[8,12]});
 const [early,noon]=h.metrics.shade.hours;
 near(early.glass.shade,1);near(early.glass.delta,0);near(early.decks[1].delta,0);
 assert.ok(noon.glass.delta>.2);
});
test('Частичный козырёк и балкон третьего этажа не удваивают площадь',()=>{
 const h=make({floors:3,coverRatio:.5,decks:[{wall:0,floor:3,u:6,span:4,projection:1.8}]});
 near(h.metrics.decks[0].coveredArea,8*.9+4*.9);
});
test('Противоположные торцы задней стены меняются местами по затенению с утра к вечеру',()=>{
 const shadows=from=>make({deck:'none',canopy:false,grade:0,
  wings:[{wall:2,from,to:from+5,depth:5,floors:1,roof:'flat',rise:0}]},
 {wall:2,front:0,day:80,hours:[8,16],step:.1,part:'none'}).metrics.shade.hours.map(t=>t.glass.shade);
 const west=shadows(.5),east=shadows(6.5);
 assert.ok(east[0]>west[0]&&east[1]<west[1]);
});
test('Порог не входит в площадь настила и не создаёт тень под собой',()=>{
 for(const step of [.15,.1,.075]){
  const h=make({canopy:false},{step,part:'none',hours:[12],seat:{deck:0,from:3.9,to:4.1,near:0,far:.06}});
  const t=h.metrics.shade.hours[0];
  near(t.decks[0].area,8*h.c.projection-h.r.door*.07);
  near(t.seat.area,0);
  assert.equal(t.seat.shade,null);
 }
});
test('Короткий навес оставляет место перед высоким окном в глубине двора',async()=>{
 const {deckObstructs,splitAtDoors}=await import('../tools/hybrid/fresh/synth/decks.mjs');
 const decks=[{wall:4,floor:2,u:2.4,span:4,projection:2.5,cover:true}];
 for(const coverRatio of [.25,1]){
  const h=make({plan:'court',deck:'none',canopy:false,decks,coverRatio},{part:'none'});
  const w=h.walls[3],o={u:2.4,width:.6,b:4.8,t:5.7};
  assert.equal(deckObstructs(h,w,o,h.decks[1],.04),coverRatio===1);
  assert.equal(splitAtDoors(h,w,2,2,2.8,1.6).length,coverRatio===1?0:1);
 }
});
