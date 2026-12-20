import test from 'node:test';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import assert from 'node:assert/strict';
const window=u=>({kind:'window',u,b:.65,t:2.55,width:1,panes:2});
const base={plan:'bar',width:12,depth:8,deck:'none',grade:0,roof:'flat'};
const house=c=>geometryOnly(lib,{...base,...c});
const room=(id,from,to)=>({id,wall:2,floor:1,from,to,use:'living'});
const row=(xs,rooms)=>house({rooms,keep:[{wall:2,openings:xs.map(window)}]}).metrics.boundaries[0].find(r=>r.wall===2);
test('Равномерная сетка, смена шага, перенос разметки и неизвестная зона',()=>{
 const rooms=[room('a',0,6),room('b',6,12)];
 const uniform=row([1,3,5,7,9,11],rooms);
 assert.equal(uniform.steps[2].kind,'room');
 assert.equal(uniform.steps[2].excess,0);
 const xs=[1,3,5,8,10];
 assert.equal(row(xs,rooms).steps[2].excess,1);
 const moved=row(xs,[room('a',0,4),room('b',4,12)]);
 assert.equal(moved.steps[2].kind,'inside');
 assert.equal(moved.steps[1].kind,'room');
 assert.equal(row(xs,[rooms[0]]).steps[2].kind,'unknown');
 assert.equal(row(xs,[room('a',0,6),room('a',6,12)]).steps[2].kind,'zone');
});
test('Крыло разбивает грань до своего карниза, выше сохраняется целая стена',()=>{
 const wing={wall:2,from:4,to:8,floors:1,depth:3,rise:0,roof:'flat'};
 const [a,b]=house({wings:[wing],keep:[{wall:2,openings:[1,3,9,11].map(window)}]}).metrics.boundaries;
 const host=a.filter(r=>r.wall===2);
 assert.equal(host.length,2);
 assert.equal(host[0].right.angle,270);
 assert.equal(host[0].right.eavesDelta,3.2);
 assert.equal(host[0].windows[1].edge,.5);
 assert.equal(host[1].left.kind,'concave');
 assert.equal(host[1].steps.length,1);
 assert.equal(a.find(r=>r.wall===5).face,'end');
 assert.equal(b.filter(r=>r.wall===2).length,1);
});
test('Отступ до обоих концов, ничья в центре и отсутствие пары через вход',()=>{
 const a=row([6],[]);
 assert.deepEqual(a.windows[0].nearest,['left','right']);
 assert.equal(a.windows[0].width,1);
 assert.equal(a.windows[0].left,5.5);
 const front=house({keep:[{wall:0,openings:[window(2),{...window(6),width:1.22,kind:'entry',panes:1,b:0,t:2.42},window(10)]}]}).metrics.boundaries[0][0];
 assert.equal(front.steps.length,0);
});
test('Низкий ряд прерывается скатом, высокий видит обе стороны',()=>{
 const wings=[{wall:2,from:4,to:8,floors:1,depth:3,rise:1.2,roof:'gable'}];
 const get=b=>house({wings,keep:[{wall:2,openings:[1,3,9,11].map(u=>({...window(u),b:b+3.2,t:5.7}))}]}).metrics.boundaries[1][2];
 const low=get(.6);
 assert.equal(low.breaks[0].reason,'roof');
 assert.ok(low.steps.every(r=>r.excess===null));
 assert.equal(get(1.5).steps[1].excess,4);
});
test('Обход контура и смещение карниза на скате в точке контакта',()=>{
 const wings=[{wall:1,from:2,to:6,floors:1,depth:3,rise:0,roof:'flat'}];
 for(const p of [{plan:'cut'},{plan:'court'},{plan:'bar',wings,roof:'shed',rise:2}]){
  const h=house(p);
  for(const [i,ring] of h.metrics.boundaries.entries()){
   assert.equal(h.storeys[i].pts.length,ring.length);
   for(const [k,r] of ring.entries())assert.ok(Math.hypot(...r.left.point.map((x,j)=>x-h.storeys[i].pts[k][j]))<1e-8);
  }
  if(p.wings)assert.deepEqual(h.metrics.boundaries[0].filter(r=>r.right.joint).map(r=>+r.right.eavesDelta.toFixed(5)),[3.7,4.7]);
 }
});
test('Сравнение соседних рядов у стыка без выдуманного шага через угол',()=>{
 const wings=[{wall:2,from:4,to:8,floors:1,depth:5,rise:0,roof:'flat'}];
 const keep=[{wall:2,openings:[1,3,9,11].map(window)},{wall:4,openings:[1,4].map(window)}];
 const ring=house({wings,keep}).metrics.boundaries[0];
 const host=ring.find(r=>r.wall===2);
 assert.equal(host.right.stepBefore,2);
 assert.equal(host.right.stepAfter,3);
 assert.equal(host.right.stepDelta,1);
 keep[1].openings.pop();
 assert.equal(house({wings,keep}).metrics.boundaries[0].find(r=>r.wall===2).right.stepDelta,null);
});
