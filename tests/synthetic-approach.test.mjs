import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
const source=new URL('../tools/hybrid/fresh/synth/',import.meta.url);
const lib=JSON.parse(readFileSync(new URL('library.json',source)));
const house=(site,c={})=>geometryOnly(lib,{plan:'bar',width:12,depth:8,deck:'none',site,...c});
const site={gate:6,depth:8,width:1,gateWidth:1.6};
const walk=(s,c)=>house({...site,...s},c).metrics.approach;
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-7,x+' ≠ '+y);
const screen=[5,4,7,5,3];
test('09/10 · от калитки по оси, со смещением и с обходом',()=>{
 const a=walk({}),b=walk({gate:2,gateWidth:1}),c=walk({obstacles:[screen]});
 near(a.length,8);near(a.ratio,1);near(a.doorAngle,0);assert.equal(a.turns.length,0);
 near(b.direct,Math.hypot(4,8));near(b.offset,-4);
 assert.ok(b.stairAngle>0&&b.length>b.direct);
 assert.equal(c.gateOffset,0);near(Math.abs(c.offset),.3);assert.ok(c.ratio>1&&c.turns.length>=2);
 const d=walk({obstacles:[screen],mode:'square'});
 assert.ok(d.length>c.length);
 near(d.length,10.7);
 assert.ok(d.turns.every(t=>Math.abs(t-90)<1e-7));
});
test('11 · одинаковая траектория при различной видимости полотна',()=>{
 const a=walk({obstacles:[[5,4,7,5,.3]]}),b=walk({obstacles:[screen]});
 assert.deepEqual(a.path,b.path);
 near(a.visible,1);near(b.visible,0);
});
test('12 · нижняя кромка лестницы, все подъёмы и отметки',()=>{
 for(const base of [.18,.45,1.8]){
  const h=house(site,{base,deck:'terrace'}),a=h.metrics.approach;
  near(a.stairs.risers*a.stairs.rise,base);
  near(a.stairs.foot,h.c.projection+(a.stairs.risers-1)*lib.rules.tread);
  near(a.length,site.depth);
  assert.equal(a.levels[0][2],-base);near(a.levels.at(-1)[2],0);
  assert.equal(a.levels.filter((p,i,v)=>i&&p[2]>v[i-1][2]).length,a.stairs.risers);
 }
});
test('Габарит по всей длине, тупик, короткий участок, конфликт на ступенях',()=>{
 for(const s of [{gate:0},{width:1.8},{depth:1},{mode:'unknown'},{gate:'6'},{unknown:0},
  {obstacles:[[0,4,5.6,5,1],[6.4,4,12,5,1]]},{obstacles:[[5.7,6,6.1,7.8,1]]},
  {obstacles:[[5,1,7,2,1]]},{obstacles:[[0,2,3,4,1],[1,3,4,5,1]]}])
  assert.throws(()=>walk(s),/Подход/);
});
test('Заданная дверь может быть смещена на площадке',()=>{
 const fixed=house(null).walls.map(w=>w.openings);
 const entry=fixed[0].find(o=>o.kind==='entry');
 entry.u+=.15;
 const h=house(site,{fixed});
 assert.deepEqual(h.walls.map(w=>w.openings),fixed);
 near(h.metrics.approach.offset,-.15);
 assert.ok(h.metrics.approach.doorAngle>0);
});
test('Калитка допускает смещение при перекрытом центре, преграда в просвете',()=>{
 const a=walk({gateWidth:4,obstacles:[[5.5,6.6,6.5,7.8,1]]});
 near(Math.abs(a.yard[0][0]-6),1);
 near(a.direct,Math.hypot(1,8));
 assert.equal(a.gateOffset,0);
});
test('Вылет лестницы и соседней площадки учитываются до выбора пути',()=>{
 assert.throws(()=>walk({depth:6.5},{deck:'terrace',projection:3,base:1.75}),/Подход/);
 const deck={wall:0,floor:1,u:2.5,span:2.5,projection:4};
 const a=walk({gate:2.5},{decks:[deck]});
 assert.ok(a.site.extra.length>0);
 assert.throws(()=>walk({obstacles:[[2,2,3,3,1]]},{decks:[deck]}),/Подход/);
});
test('Высота взгляда над землёй и высота пола влияют на видимость независимо',()=>{
 const s={obstacles:[[5,4,7,5,1.7]]};
 assert.ok(walk(s,{base:.18}).visible<walk(s,{base:.45}).visible);
 assert.ok(walk({...s,eye:1.8}).visible>walk(s).visible);
});
test('Второй этаж пропускает дорожку и низкую преграду, высокий экран врезается в плиту',()=>{
 const deck={wall:0,floor:2,u:3.5,span:2.5,projection:3,cover:false};
 const c={decks:[deck]},s={gate:2.5};
 assert.deepEqual(walk(s,c).yard,walk(s).yard);
 assert.doesNotThrow(()=>walk({...s,obstacles:[[2.8,1.3,4,2.4,.8]]},c));
 assert.throws(()=>walk({...s,obstacles:[[2.8,1.3,4,2.4,4]]},c),/пересечение/);
});
test('Прямой выход к нижней ступени после обхода',()=>{
 const r=walk({gate:2,gateWidth:1,obstacles:[[0,3,5.5,4,2]]});
 near(r.stairAngle,0);
});
test('Старт у края открытой калитки короче, чем в центре',()=>{
 const r=walk({gateWidth:4,obstacles:[[4.5,4,6.4,5,2]]});
 near(r.crossing,6.9);
 assert.ok(r.length<8.27);
 near(r.offset,.9);
 near(r.gateOffset,0);
});
