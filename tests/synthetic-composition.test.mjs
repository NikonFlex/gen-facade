import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly,roofAt} from '../tools/hybrid/fresh/synth/core.mjs';
import {mirrorIoU,alignRow,describe} from '../tools/hybrid/fresh/synth/composition.mjs';

const config=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const make=c=>geometryOnly(config,c);
const win=(u,b=1,t=2,width=1)=>({kind:'window',panes:1,u,b,t,width});
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-8, a+' vs '+b);

test('04/35 · маска не обрезается при отражении за границы стены',()=>{
 assert.equal(mirrorIoU([],3),null);
 assert.equal(mirrorIoU([win(2),win(8)],5),1);
 assert.equal(mirrorIoU([win(2),win(8)],2),1/3);
 assert.equal(mirrorIoU([win(2),win(8)],4),0);
 close(mirrorIoU([win(2),win(8,1.5,2.5)],5),1/3);
});
test('02 · равная высота, один подходящий ориентир, неопределённость',()=>{
 assert.equal(alignRow([win(2)],.01).kind,'few');
 assert.equal(alignRow([win(2),win(4)],.01).kind,'ambiguous');
 assert.equal(alignRow([win(2),win(4,1.2)],.01).kind,'top');
 assert.equal(alignRow([win(2),win(4,1.2,1.8)],.01).kind,'middle');
 assert.equal(alignRow([win(2),win(4,1,1.7)],.01).kind,'bottom');
 assert.equal(alignRow([win(2),win(4,1.2,2.2)],.01).kind,'other');
});
test('09/34/35/56 · независимые оси, площадка следует за входом',()=>{
 const h=make({entryAt:.3,ridgeAt:.6});
 const a=h.composition.walls[0];
 close(a.entry,3.6);close(a.axis,6);close(a.gable.u,7.2);
 close(a.gable.u, h.c.width*.6);
 close(roofAt(h.planes,a.gable.u,0),h.eaves+h.c.rise);
 assert.ok(h.platforms.filter(p=>p.role==='accent').every(p=>p.center[0]===a.entry));
 assert.equal(a.sameAxes,false);
 assert.equal(make().composition.walls[0].sameAxes,true);
 assert.equal(make({roof:'hip'}).composition.walls[0].gable,null);
 assert.equal(make({roof:'flat'}).composition.walls[0].gable,null);
 assert.throws(()=>make({width:8,entryAt:.2,span:6}),/площадк/i);
});
test('01/05/22/23/24/28/30/38 · пустоты, равные максимумы и порядок записей',()=>{
 const h=make({plan:'bar',roles:['street','blank','side','garden']});
 const empty=h.composition.walls[1];
 assert.equal(empty.centroid,null);
 assert.equal(empty.windowMirror,null);
 assert.equal(empty.levels[0].alignment.kind,'few');
 const front=h.composition.walls[0];
 assert.ok(front.largest.length>=2);
 assert.ok(front.levels[1].axes.every(v=>v.distance<1e-7));
 assert.ok(front.largest.every(o=>o.height>0&&o.edge>=0));
 for(const wall of h.walls)wall.openings.reverse();
 assert.deepEqual(describe(h),h.composition);
});
test('Порядок выбора · мягкие цели отдельно от запретов, fixed без перестановки',()=>{
 const h=make({entryAt:.35,order:'entry'});
 assert.ok(h.choice.candidates.some(a=>a.loss?.order>0));
 const fixed=h.walls.map(w=>w.openings);
 const other=make({entryAt:.35,fixed,order:'wall',theme:2});
 assert.deepEqual(other.walls,h.walls);
 assert.throws(()=>make({order:'gable',roof:'shed'}),/фронтон/i);
 assert.throws(()=>make({order:'fake'}));
});
test('Вход не голосует за симметрию, нижняя дверь отдельно от нижнего окна',async()=>{
 const {orderLoss}=await import('../tools/hybrid/fresh/synth/composition.mjs');
 const h=make({plan:'bar',entryAt:.3,order:'entry'});
 const w=h.walls[0];
 w.openings=w.openings.filter(o=>o.kind!=='window');
 assert.equal(orderLoss(h),1);
 w.openings.push(win(9));
 assert.equal(orderLoss(h),1);
 w.openings=[w.openings[0],win(3.6,4,5)];
 const upper=describe(h).walls[0].levels[1];
 assert.equal(upper.unpaired,1);
 assert.equal(upper.unpairedWithDoors,0);
});
test('Фронтон · дверь на оси и парные окна',async()=>{
 const {orderLoss}=await import('../tools/hybrid/fresh/synth/composition.mjs');
 const h=make({plan:'bar',floors:1,deck:'none',order:'gable'});
 const w=h.walls[0];
 w.openings=[w.openings.find(o=>o.kind==='entry'),win(3),win(9)];
 assert.equal(describe(h).walls[0].gable.pairs,1);
 assert.equal(orderLoss(h),0);
 w.openings[2].width=1.5;
 assert.ok(orderLoss(h)>0);
 w.openings[2].width=1;
 w.openings.push(win(11));
 assert.ok(orderLoss(h)>0);
 w.openings.pop();
 w.openings.pop();
 assert.ok(orderLoss(h)>0);
 assert.equal(describe(h).walls[0].gable.pairs,0);
 assert.equal(describe(h).walls[0].levels[0].axes,null);
 for(const wall of h.walls)wall.openings=[win(2),win(4)];
 assert.deepEqual(describe(h).levels[0].width.range,[0,0]);
 assert.equal(describe(h).levels[0].nearest[0].controlMean,0);
});
test('При повороте дома нумерация остальных стен не влияет на измерение грани',()=>{
 const h=make({entryAt:.3,ridgeAt:.6});
 const turn=([x,z])=>[-z,x];
 const walls=h.walls.map(w=>({...w,start:turn(w.start),end:turn(w.end)}));
 walls.push(walls.shift());
 assert.deepEqual(describe({...h,walls}).walls.at(-1),h.composition.walls[0]);
});
