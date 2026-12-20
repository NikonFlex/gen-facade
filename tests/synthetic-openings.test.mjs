import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {measureRow,measureHouse} from '../tools/hybrid/fresh/synth/openings.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const make=c=>geometryOnly(lib,c);
const opening=(u,width=1,panes=1,kind='window')=>({u,width,panes,b:0,t:2,kind});
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-8, x+' vs '+y);

test('06/07/29 · одинаковая площадь при разной частоте и разных переплётах',()=>{
 const one=measureRow([opening(5,2)],10,3);
 const two=measureRow([opening(2),opening(8)],10,3);
 const divided=measureRow([opening(5,2,3)],10,3);
 near(one.windowArea,4);
 near(one.glassArea,1.86**2);
 near(divided.glassArea,1.76*1.86);
 near(one.windowRatio,two.windowRatio);
 assert.ok(one.glassArea>two.glassArea);
 assert.equal(two.frequency,2);
 near(two.longestBlank,5);
 const door=measureRow([opening(3,1,1,'entry'),opening(7,2,2,'exit')],10,3);
 near(door.windowRatio,0);
 near(door.glassArea,0);
 near(door.exitGlass,1.81*1.86);
 near(door.openToSolid,6/24);
 near(door.longestBlank,2.5);
 assert.equal(door.meanWidth,null);
});
test('03/51 · одинаковые простенки в другом порядке',()=>{
 const gaps=axes=>measureRow(axes.map(x=>opening(x+1)),16,3);
 const a=gaps([0,2,6,8,12,14]),b=gaps([0,4,6,8,10,14]);
 near(a.lag2,0);near(b.lag2,4/3);
 assert.deepEqual(a.piers,[1,3,1,3,1]);
 assert.equal(gaps([2,4]).lag2,null);
});
test('06 · фронтон учитывается отдельно, цоколь не входит',()=>{
 const h=make({plan:'bar'}),r=measureHouse(h);
 near(r.wallArea,40*6.4);near(r.envelopeArea,r.wallArea+24);
 near(r.windowArea,r.walls.reduce((n,w)=>n+w.windowArea,0));
 near(r.windowRatio,measureHouse(make({plan:'bar',grade:0,base:.65})).windowRatio);
});
test('Роли стен и зоны комнат не меняют заданные проёмы',()=>{
 const roles=['street','blank','garden','side'];
 const rooms=[{wall:3,floor:1,from:0,to:4,use:'bath'},{wall:3,floor:1,from:4,to:8,use:'storage'}];
 const h=make({plan:'bar',roles,rooms});
 assert.equal(h.walls[1].openings.length,0);
 const bath=h.walls[3].openings.filter(o=>o.b<3.2);
 assert.equal(bath.length,1);
 assert.ok(bath[0].b>=1.2&&bath[0].u+bath[0].width/2<4);
 const fixed=h.walls.map(w=>w.openings);
 assert.deepEqual(make({plan:'bar',fixed,seed:456,composition:'open'}).walls,h.walls);
 assert.throws(()=>make({plan:'bar',roles:roles.slice(1)}),/рол/i);
 assert.throws(()=>make({plan:'bar',rooms:[...rooms,rooms[0]]}),/перекрыт/i);
});
test('Свободное размещение · выбор воспроизводим и видны отказы',()=>{
 const a=make(),b=make({composition:'open'});
 assert.ok(a.choice.candidates.length>=3);
 assert.deepEqual(make().choice,a.choice);
 assert.ok(a.metrics.frequency<b.metrics.frequency);
 assert.ok(a.metrics.walls.some(w=>w.windows===0));
 assert.ok(a.metrics.walls.some(w=>w.role==='garden'&&w.windows>0));
 assert.throws(()=>make({roles:['blank','blank','blank','blank','blank','blank']}),/окон|вход/i);
});
test('D66 · глухие торцы, выход во двор и неполное задание',()=>{
 for(let seed=0;seed<30;seed++){
  const h=make({plan:'court',seed,composition:'quiet'});
  for(const i of [3,4,5])assert.notEqual(h.brief.roles[i],'blank');
 }
 const zone={wall:1,floor:1,from:0,to:4,use:'living'};
 assert.throws(()=>make({plan:'bar',roles:['street','blank','garden','side'],rooms:[zone]}),/без окон/);
 const a=make({plan:'bar',rooms:[zone]});
 assert.ok(a.walls[1].openings.some(o=>o.b<3&&o.u>4));
 assert.throws(()=>make({plan:'bar',roles:['street','blank','blank','blank'],target:.40}),/цель/i);
 assert.throws(()=>make({plan:'bar',target:.68}),/цель/i);
});
test('D66 · при равной площади парная группировка выбирается по расположению',()=>{
 const a=make({plan:'bar',width:16,depth:12,profile:'narrow',rhythm:'paired'});
 const axis=a.choice.candidates.find(v=>v.name==='Оси');
 const pairs=a.choice.candidates.find(v=>v.name==='Пары');
 near(axis.ratio,pairs.ratio);
 assert.ok(axis.loss.group>pairs.loss.group);
 assert.ok(pairs.score<axis.score);
 assert.ok(Array.from({length:24},(_,seed)=>make({rhythm:'paired',seed})).some(h=>h.choice.selected==='Пары'));
});
test('D66 · последовательные seed допускают оба решения боковой стены',()=>{
 for(const start of [0,1000,2000,3000]){
  const decisions=Array.from({length:64},(_,i)=>make({seed:start+i}).brief.roles.includes('blank'));
  assert.ok(decisions.some(Boolean)&&!decisions.every(Boolean));
 }
});
test('D66 · пользовательская цель меняет размеры, но не подменяет фиксированные данные',()=>{
 const h=make({target:.12});
 near(h.metrics.windowRatio,.12);
 const fixed=h.walls.map(w=>w.openings);
 assert.throws(()=>make({fixed,target:.3}),/цель/i);
 assert.throws(()=>make({fixed,roles:['street','side','blank','garden','garden','side']}),/без окон/);
 const auto=make({fixed,seed:600});
 for(const w of auto.metrics.walls)if(w.role==='blank')assert.equal(w.windows,0);
});
