import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {streetRooms} from '../tools/hybrid/fresh/synth/streetRooms.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const win=u=>({kind:'window',u,width:1,b:.6,t:2.4,panes:2});
const door=u=>({kind:'entry',u,width:1.22,b:0,t:2.42,panes:1});
const rightReport=h=>streetRooms(h,'right');
const roles=['street','side','garden','side'];
const plot={front:180,bounds:[-4,-8,16,12],streets:{front:[0],right:[1]}};
const base={plan:'bar',width:12,depth:8,grade:0,deck:'none',plot,floors:1};
const make=(options={})=>geometryOnly(lib,{...base,...options,plot:options.plot===undefined?structuredClone(plot):options.plot});
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,a+' != '+b);
const cornerRooms=[
 {id:'Зал',wall:0,floor:1,from:1,to:11,use:'living',floorArea:20},
 {id:'Зал',wall:1,floor:1,from:.8,to:3.8,use:'living'},
 {id:'Кухня',wall:1,floor:1,from:4.2,to:7.2,use:'kitchen',floorArea:16}
];
const room={id:'Зал',wall:0,floor:1,from:1,to:11,use:'living'};
function fromFixed(fixed,rooms=[room],options={}){
 const r=make({rooms,roles,fixed,...options}).metrics.streetRooms.right;
 assert.ok(r.applicable);
 return r;
}

test('Угловая комната считается один раз, флаги обоих фронтов раздельные',()=>{
 const h=make({rooms:cornerRooms});
 const r=h.metrics.streetRooms.right;
 assert.equal(r.applicable,true);
 assert.equal(r.street,'right');
 assert.deepEqual(r.walls,{entry:[0],street:[1]});
 assert.equal(r.rooms.length,2);
 const hall=r.rooms.find(x=>x.id==='Зал'),kitchen=r.rooms.find(x=>x.id==='Кухня');
 assert.equal(hall.floor,1);
 assert.deepEqual(hall.uses,['living']);
 assert.deepEqual(hall.zones.map(z=>z.wall),[0,1]);
 assert.equal(hall.entry,true);
 assert.equal(hall.street,true);
 assert.equal(hall.corner,true);
 assert.equal(kitchen.entry,false);
 assert.equal(kitchen.street,true);
 assert.equal(kitchen.corner,false);
 assert.deepEqual(r.counts,{rooms:2,entry:1,street:2,corner:1,blank:0});
 assert.ok(r.proximity.applicable);
 assert.ok(r.proximity.windows.length>0);
 assert.ok(r.proximity.windows.every(w=>w.wall===0&&w.id==='Зал'));
 assert.ok(h.walls[1].openings.some(o=>o.kind==='window'));
 const same=streetRooms(h);
 assert.equal(same.walls.street[0],0);
 assert.equal(same.rooms.find(x=>x.id==='Зал').corner,false);
 assert.equal(same.rooms.find(x=>x.id==='Кухня').entry,false);
 assert.equal(same.counts.corner,0);
});

test('Роли не влияют на стороны, этажи и назначение',()=>{
 const h=make({rooms:cornerRooms});
 const fixed=h.walls.map(w=>w.openings);
 const other=make({rooms:cornerRooms,fixed,roles:['street','garden','side','side']});
 assert.deepEqual(streetRooms(other,'right'),streetRooms(h,'right'));
});

test('Близость окон к entry измеряется отдельно от выбора стороны',()=>{
 const rows=[[win(3),
  door(6),
  win(8.5)],[],[],[]];
 const r=fromFixed(rows);
 assert.equal(r.proximity.applicable,true);
 assert.deepEqual(r.proximity.entry,{wall:0,u:6,width:1.22});
 assert.equal(r.proximity.windows.length,2);
 const [near,far]=r.proximity.windows;
 assert.equal(near.u,8.5);
 close(near.distance,2.5);
 close(near.gap,1.39);
 assert.equal(far.u,3);
 close(far.distance,3);
 close(far.gap,1.89);
 assert.equal(r.rooms[0].entry,true);
 assert.equal(r.rooms[0].street,false);
 assert.equal(r.rooms[0].corner,false);
 const moved=make({entryAt:.625,rooms:[room],roles,fixed:[
  [win(3),
   door(7.5),
   win(10)],[],[],[]]});
 const shifted=streetRooms(moved,'right');
 assert.deepEqual(shifted.rooms[0].zones,r.rooms[0].zones);
 assert.deepEqual({entry:shifted.rooms[0].entry,street:shifted.rooms[0].street,corner:shifted.rooms[0].corner},
  {entry:r.rooms[0].entry,street:r.rooms[0].street,corner:r.rooms[0].corner});
 assert.deepEqual(shifted.proximity.windows.map(w=>w.u),[10,3]);
 close(shifted.proximity.windows[0].distance,2.5);
 close(shifted.proximity.windows[1].distance,4.5);
});

test('Глухие зоны, этажи и несколько назначений сохраняются',()=>{
 const rooms=[
  {id:'Кухня-гостиная',wall:0,floor:1,from:1,to:11,use:'living',floorArea:20},
  {id:'Кухня-гостиная',wall:1,floor:1,from:.8,to:3.8,use:'kitchen'},
  {id:'Кухня-гостиная',wall:2,floor:1,from:1,to:11,use:'storage',optional:true},
  {id:'Спальня',wall:0,floor:2,from:1,to:11,use:'bedroom',floorArea:15},
  {id:'Кладовая',wall:2,floor:2,from:1,to:11,use:'storage'}
 ];
 const rows=[[
  win(3),
  door(6),
  {kind:'window',u:4,width:1,b:3.8,t:5.6,panes:2}
 ],[win(2)],[],[]];
 const r=fromFixed(rows,rooms,{floors:2,roles:["street","street","blank","side"]});
 assert.equal(r.rooms.length,3);
 const big=r.rooms.find(x=>x.id==='Кухня-гостиная');
 assert.deepEqual(big.uses,['living','kitchen','storage']);
 assert.deepEqual(big.zones.map(z=>z.wall),[0,1,2]);
 assert.equal(big.zones.find(z=>z.wall===2).windows,0);
 assert.equal(big.entry,true);
 assert.equal(big.street,true);
 assert.equal(big.corner,true);
 const bedroom=r.rooms.find(x=>x.id==='Спальня');
 assert.equal(bedroom.floor,2);
 assert.deepEqual(bedroom.uses,['bedroom']);
 assert.equal(bedroom.entry,true);
 assert.equal(bedroom.street,false);
 assert.equal(bedroom.corner,false);
 const blank=r.rooms.find(x=>x.id==='Кладовая');
 assert.equal(blank.floor,2);
 assert.ok(blank.zones.every(z=>z.windows===0));
 assert.equal(blank.entry,false);
 assert.equal(blank.street,false);
 assert.equal(r.counts.blank,1);
 assert.deepEqual(r.proximity.windows.map(w=>w.id),["Кухня-гостиная"]);
 close(r.proximity.windows[0].distance,3);
 assert.equal(big.streetWindows,1);
});

test('Окно вне явных комнат не приписывается комнате',()=>{
 const rows=[[win(3),
  door(6),
  win(10)],[],[],[]];
 const h=make({rooms:[{...room,from:1,to:5}],roles,fixed:rows});
 const r=rightReport(h);
 assert.equal(r.rooms.length,1);
 assert.deepEqual(r.proximity.windows.map(w=>w.id),['Зал',null]);
 assert.equal(r.proximity.windows[0].u,3);
 assert.equal(r.proximity.windows[1].u,10);
});

test('Недостаточно данных · явная неприменимость',()=>{
 const noPlot=make({plot:null,rooms:[room]});
 assert.equal(streetRooms(noPlot).applicable,false);
 assert.match(streetRooms(noPlot).reason,/plot|улиц/i);
 const noRooms=make();
 const none=streetRooms(noRooms);
 assert.equal(none.applicable,false);
 assert.match(none.reason,/комнат/i);
 const noId=make({rooms:[{...room}]});
 delete noId.c.rooms[0].id;
 const unnamed=streetRooms(noId);
 assert.equal(unnamed.applicable,false);
 assert.match(unnamed.reason,/id|комнат/i);
 const h=make({rooms:[room]});
 for(const street of ['left',42,null]){
  const bad=streetRooms(h,street);
  assert.equal(bad.applicable,false);
  assert.match(bad.reason,/улиц/i);
 }
 const empty=make({rooms:[room]});
 empty.c.plot.streets.right=[];
 const blank=streetRooms(empty,'right');
 assert.equal(blank.applicable,false);
 assert.match(blank.reason,/стен|улиц/i);
});

test('Нет входа · стороны считаются, близость неприменима',()=>{
 const h=make({rooms:[room]});
 h.walls[0].openings=h.walls[0].openings.filter(o=>o.kind!=='entry');
 const r=rightReport(h);
 assert.ok(r.applicable);
 assert.equal(r.rooms[0].entry,true);
 assert.equal(r.proximity.applicable,false);
 assert.match(r.proximity.reason,/вход/i);
});

test('Нет окон на входной стене · пустой список, а не неприменимость',()=>{
 const rows=[[door(6)],[],[],[]];
 const r=fromFixed(rows,[{...room,use:"storage"}]);
 assert.equal(r.proximity.applicable,true);
 assert.deepEqual(r.proximity.windows,[]);
});

test('Две грани одной улицы не дают вторую улицу, глухой участок сохраняется',()=>{
 const h=make({rooms:[room,{id:'Зал',wall:1,floor:1,from:1,to:6,use:'storage'}]});
 const r=h.metrics.streetRooms.right.rooms[0];
 assert.equal(r.street,true);
 assert.equal(r.streetWindows,0);
 assert.ok(r.entryWindows>0);
 h.c.plot.streets.front=[0,1];
 assert.equal(streetRooms(h).counts.corner,0);
});

test('Запас у входа сохраняет простенок, заданные окна при конфликте отклоняются',()=>{
 const h=make({rooms:[room]});
 const fixed=h.walls.map(w=>w.openings);
 const gap=streetRooms(h).proximity.windows[0].gap;
 assert.throws(()=>make({rooms:[room],fixed,entryGap:gap+.01}),/вход/);
 assert.deepEqual(make({rooms:[room],fixed,entryGap:gap}).walls,h.walls);
 const r=make({rooms:[room],entryGap:2}).metrics.streetRooms.front;
 assert.ok(r.proximity.windows.length>0);
 for(const w of r.proximity.windows)assert.ok(w.gap>=2-1e-8);
 assert.throws(()=>make({entryGap:-1}));
});

test('Ближайшее по краю окно может быть дальше по оси',()=>{
 const rows=[[{...win(3.5),width:2.4},door(6),{...win(8.4),width:.8}],[],[],[]];
 const [wide,narrow]=fromFixed(rows).proximity.windows;
 assert.ok(wide.distance>narrow.distance);
 close(wide.gap,.69);
 close(narrow.gap,1.39);
 assert.throws(()=>make({plot:null,composition:'legacy',entryGap:1}),/вход/);
});
