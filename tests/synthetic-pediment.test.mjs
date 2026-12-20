import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {pediment} from '../tools/hybrid/fresh/synth/pediment.mjs';

const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const close=(a,b,msg='')=>assert.ok(Math.abs(a-b)<1e-7,msg+': '+a+' vs '+b);
const make=(opts={})=>geometryOnly(lib,{plan:'bar',width:12,depth:8,floors:2,roof:'gable',deck:'none',...opts});
const noAttachments=back=>{
 assert.deepEqual(back.decks,[]);
 assert.deepEqual(back.projections,[]);
 assert.deepEqual(back.alignedWith,[]);
};
const byWall=(h,index)=>pediment(h).find(g=>g.wall===index);

test('Смещённый конёк основной крыши · ось, центр стены и доли ширины',()=>{
 const h=make({ridgeAt:.6});
 const g=pediment(h);
 assert.equal(g.length,2);
 const front=byWall(h,0),back=byWall(h,2);
 close(front.length,12);close(front.axis,7.2);close(front.axisShare,.6);
 close(front.centre,6);close(front.offset,1.2);close(front.offsetShare,.1);
 close(back.axis,4.8);close(back.axisShare,.4);
 close(back.offset,-1.2);close(back.offsetShare,-.1);
 assert.equal(front.block,null);assert.equal(back.block,null);
 assert.deepEqual(g.map(x=>x.wall),[0,2]);
});

test('Дверь и настил на той же стене · метры, доли и несовпадение осей',()=>{
 const h=make({ridgeAt:.6,entryAt:.5});
 const front=byWall(h,0),back=byWall(h,2);
 const doors=front.openings.filter(o=>o.kind!=='window');
 assert.equal(doors.length,1);
 assert.equal(doors[0].kind,'entry');
 close(doors[0].u,6);close(doors[0].uShare,.5);
 close(doors[0].distance,-1.2);close(doors[0].distanceShare,-.1);
 const deck=front.decks.find(d=>d.id===0);
 assert.equal(deck.source,'deck');
 close(deck.u,6);close(deck.uShare,.5);
 close(deck.distance,-1.2);close(deck.distanceShare,-.1);
 assert.deepEqual(front.projections,[]);
 assert.deepEqual(front.alignedWith,[]);
 assert.equal(back.openings.filter(o=>o.kind!=='window').length,0);
 noAttachments(back);
});

test('Совпадение вершины с дверью и серединой стены',()=>{
 const h=make({ridgeAt:.5});
 const front=byWall(h,0);
 close(front.axis,6);close(front.centre,6);close(front.offset,0);close(front.offsetShare,0);
 const entry=front.openings.find(o=>o.kind==='entry');
 close(entry.u,6);close(entry.distance,0);close(entry.distanceShare,0);
 const deck=front.decks.find(d=>d.id===0);
 close(deck.u,6);close(deck.distance,0);close(deck.distanceShare,0);
 assert.deepEqual(front.projections,[]);
 assert.deepEqual(front.alignedWith,['door','centre']);
 assert.equal(front.openings.filter(o=>o.kind==='exit').length,0);
});

test('Смещённый вход выравнивает вершину с дверью, а не с центром стены',()=>{
 const h=make({ridgeAt:.3,entryAt:.3});
 const front=byWall(h,0);
 close(front.axis,3.6);close(front.offset,-2.4);close(front.offsetShare,-.2);
 const entry=front.openings.find(o=>o.kind==='entry');
 close(entry.u,3.6);close(entry.distance,0);close(entry.distanceShare,0);
 const deck=front.decks.find(d=>d.id===0);
 close(deck.u,3.6);close(deck.distance,0);
 assert.deepEqual(front.projections,[]);
 assert.deepEqual(front.alignedWith,['door']);
});

test('Ломаный скат и несимметричные уклоны не сдвигают ось конька',()=>{
 const h=make({ridgeAt:.3,fold:.5,breakRun:.35});
 const front=byWall(h,0),back=byWall(h,2);
 close(front.axis,3.6);close(front.axisShare,.3);
 close(back.axis,8.4);close(back.offset,2.4);
 assert.equal(h.metrics.roofSection.folded,true);
 assert.ok(h.walls[0].top.length>=5);
});

test('Фронтон крыла · только физический торец, без выдуманных граней',()=>{
 const wing={wall:1,from:1,to:7,depth:4,floors:1,roof:'gable',rise:1.6};
 const h=make({roof:'hip',wings:[wing]});
 const g=pediment(h);
 assert.equal(g.length,1);
 const w=g[0];
 assert.equal(w.wall,5);assert.equal(w.block,1);
 close(w.length,6);close(w.axis,3);close(w.axisShare,.5);
 close(w.centre,3);close(w.offset,0);close(w.offsetShare,0);
 assert.equal(w.openings.filter(o=>o.kind!=='window').length,0);
 assert.deepEqual(w.decks,[]);assert.deepEqual(w.projections,[]);
 assert.deepEqual(w.alignedWith,['centre']);
 assert.deepEqual(g.map(x=>x.wall),[5]);
});

test('Плоская, односкатная и вальмовая крыши не дают фронтонов',()=>{
 for(const roof of ['flat','shed','hip']){
  const h=make({roof,rise:.4});
  assert.deepEqual(pediment(h),[],roof);
 }
});

test('Несколько дверей и настилов на одной стене · без усреднения',()=>{
 const decks=[
  {wall:2,floor:1,u:3,span:2.4,projection:1.5,cover:false},
  {wall:2,floor:1,u:9,span:2.4,projection:1.5,cover:false},
 ];
 const h=make({ridgeAt:.5,decks});
 const back=byWall(h,2);
 const doors=back.openings.filter(o=>o.kind!=='window');
 assert.equal(doors.length,2);
 assert.equal(back.decks.length,2);
 assert.deepEqual(doors.map(o=>o.u),[3,9]);
 assert.deepEqual(back.decks.map(d=>d.u),[3,9]);
 for(const [i,u] of [[0,3],[1,9]]){
  close(doors[i].u,u);close(doors[i].uShare,u/12);
  close(doors[i].distance,u-6);close(doors[i].distanceShare,(u-6)/12);
  assert.equal(back.decks[i].source,'deck');
  close(back.decks[i].u,u);close(back.decks[i].uShare,u/12);
  close(back.decks[i].distance,u-6);close(back.decks[i].distanceShare,(u-6)/12);
 }
 assert.deepEqual(back.projections,[]);
 assert.deepEqual(back.alignedWith,['centre']);
});

test('Настил без двери и дверь без настила читаются раздельно',()=>{
 const deck={wall:2,floor:1,u:3,span:2.4,projection:1.5,cover:false};
 const withoutDoor=make({ridgeAt:.6,decks:[deck]});
 withoutDoor.walls[2].openings=withoutDoor.walls[2].openings.filter(o=>o.kind==='window');
 let back=byWall(withoutDoor,2);
 assert.equal(back.openings.filter(o=>o.kind!=='window').length,0);
 assert.equal(back.decks.length,1);
 close(back.decks[0].u,3);close(back.decks[0].distance,-1.8);
 close(back.decks[0].distanceShare,-.15);
 assert.deepEqual(back.projections,[]);
 assert.deepEqual(back.alignedWith,[]);

 const withoutDeck=make({ridgeAt:.6,decks:[deck]});
 withoutDeck.decks=[];
 back=byWall(withoutDeck,2);
 const doors=back.openings.filter(o=>o.kind!=='window');
 assert.equal(doors.length,1);
 close(doors[0].u,3);close(doors[0].distance,-1.8);
 close(doors[0].distanceShare,-.15);
 noAttachments(back);
});

test('Разные стороны · Г-образный план, вершина не в центре стены',()=>{
 const h=make({plan:'wing',ridgeAt:.5});
 const g=pediment(h);
 assert.deepEqual(g.map(x=>x.wall),[0,2]);
 const side=byWall(h,2);
 close(side.length,7.2);close(side.axis,6);close(side.axisShare,5/6);
 close(side.centre,3.6);close(side.offset,2.4);close(side.offsetShare,1/3);
});

test('Дворовый торец · физический треугольник под скатом, а не декор',()=>{
 const h=make({plan:'court',ridgeAt:.5});
 const g=pediment(h);
 assert.deepEqual(g.map(x=>x.wall),[0,4]);
 const inner=byWall(h,4);
 close(inner.length,4.8);close(inner.axis,2.4);close(inner.axisShare,.5);
 close(inner.centre,2.4);close(inner.offset,0);close(inner.offsetShare,0);
});

test('Пустой вход и отсутствующие элементы · пустые массивы без выдуманных чисел',()=>{
 assert.deepEqual(pediment({walls:[]}),[]);
 assert.deepEqual(pediment({}),[]);
 const h=make({ridgeAt:.6});
 const back=byWall(h,2);
 assert.equal(back.block,null);
 assert.deepEqual(back.openings.filter(o=>o.kind!=='window'),[]);
 noAttachments(back);
});

test('Выступ · центр крыла на w.join, настил отдельно и не подменяет его',()=>{
 const wing={wall:2,from:1,to:6,depth:3,floors:1,roof:'gable',rise:1.6};
 const deck={wall:2,floor:1,u:10,span:2,projection:1.5,cover:false};
 const h=geometryOnly(lib,{plan:'bar',width:12,depth:8,floors:2,roof:'gable',ridgeAt:.5,deck:'none',wings:[wing],decks:[deck]});
 const back=byWall(h,2);
 assert.equal(back.projections.length,1);
 assert.equal(back.projections[0].source,'wing');
 assert.equal(back.projections[0].id,1);
 assert.equal(back.projections[0].from,1);assert.equal(back.projections[0].to,6);
 close(back.projections[0].u,3.5);close(back.projections[0].uShare,3.5/12);
 close(back.projections[0].distance,-2.5);close(back.projections[0].distanceShare,-2.5/12);

 assert.equal(back.decks.length,1);
 assert.equal(back.decks[0].source,'deck');
 assert.notEqual(back.decks[0].u,back.projections[0].u);
 close(back.decks[0].u,10);close(back.decks[0].uShare,10/12);
 close(back.decks[0].distance,4);close(back.decks[0].distanceShare,1/3);

 const exit=back.openings.find(o=>o.kind==='exit');
 close(exit.u,10);close(exit.uShare,10/12);
 close(exit.distance,4);close(exit.distanceShare,1/3);
 for(const rows of [back.openings,back.decks,back.projections])for(const row of rows){
  close(row.distance,row.u-back.axis);
  close(row.uShare,row.u/back.length);
  close(row.distanceShare,row.distance/back.length);
 }
 assert.deepEqual(back.alignedWith,['centre']);

 const wingGable=byWall(h,5);
 assert.equal(wingGable.block,1);
 assert.deepEqual(wingGable.projections,[]);
 assert.deepEqual(wingGable.decks,[]);
});

test('Крыло по центру стены выравнивает вершину с выступом и центром, но не с дверью',()=>{
 const wing={wall:2,from:3,to:9,depth:3,floors:1,roof:'gable',rise:1.6};
 const h=geometryOnly(lib,{plan:'bar',width:12,depth:8,floors:2,roof:'gable',ridgeAt:.5,deck:'none',wings:[wing]});
 const back=byWall(h,2);
 assert.equal(back.projections.length,1);
 close(back.projections[0].u,6);close(back.projections[0].uShare,.5);
 close(back.projections[0].distance,0);close(back.projections[0].distanceShare,0);
 assert.deepEqual(back.decks,[]);
 assert.deepEqual(back.alignedWith,['projection','centre']);
});

test('Простой массив записей · без синонимов, скрытых полей и циклов',()=>{
 const h=make({ridgeAt:.6});
 const g=pediment(h);
 assert.deepEqual(Object.keys(g),['0','1']);
 assert.doesNotThrow(()=>JSON.stringify(g));
 const front=g[0];
 assert.deepEqual(Object.keys(front),['wall','block','length','axis','axisShare','centre','offset','offsetShare','openings','decks','projections','alignedWith']);
 assert.deepEqual(Object.keys(front.openings[0]),['kind','u','uShare','distance','distanceShare','width','height','floor']);
 assert.deepEqual(Object.keys(front.decks[0]),['source','id','kind','attachment','floor','u','uShare','distance','distanceShare','span','depth']);
 for(const name of ['center','wallCentre','wallCenter','gables','items','list','count','ridge','ridgeAxis','door','projection','alignment','aligned'])assert.equal(name in front,false,name);
 assert.equal('gables' in g,false);
 assert.equal('gable' in g,false);
});
