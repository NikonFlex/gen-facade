import {readFileSync} from "node:fs";
import {test} from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {ids,build} from '../tools/hybrid/fresh/synth/deck21.mjs';

const bridge={plan:'court',width:12,depth:10,deck:'none',grade:0,
 decks:[{wall:3,across:5,u:2.1,floor:1,span:2.2,cover:true}]};
const house=c=>geometryOnly(lib,{...lib.defaults,...c});
const variants=[89,90,91,92,93,94,95,96,97,98,99,100,101,102,103,104,105,107];
const example=id=>id===107?bridge:[103,104].includes(id)?{deck:'terrace'}:{};
const eps=1e-8;
const xs=p=>p.points.map(([x])=>x);
const ys=p=>p.points.map(([,y])=>y);
function checkShape(p,w){
 assert.match(p.color,/^#[0-9a-f]{6}$/i);
 assert.ok(Number.isFinite(p.z+p.depth)&&p.z>=0&&p.depth>0);
 assert.ok(w.openings[p.opening]?.kind!=='window'&&w.openings[p.opening]);
 assert.ok(p.points.length>=3&&p.points.flat().every(Number.isFinite));
 assert.ok(Math.min(...xs(p))>=0&&Math.max(...xs(p))<=w.length);
 assert.equal(new Set(p.points.map(String)).size,p.points.length);
 // Strictly convex CCW faces suffice for these primitives, including each half of a cross.
 for(const [i,[x,y]] of p.points.entries()){
  const [u,v]=p.points[(i+1)%p.points.length];
  for(const [a,b] of p.points)assert.ok((u-x)*(b-y)-(v-y)*(a-x)>=-eps);
 }
 assert.ok(p.points.reduce((sum,[x,y],i)=>{
  const [u,v]=p.points[(i+1)%p.points.length];
  return sum+x*v-y*u;
 },0)>eps);
}
function separated(a,b){
 return a.points.some(([x,y],i)=>{
  const [u,v]=a.points[(i+1)%a.points.length];
  return b.points.every(([s,t])=>(u-x)*(t-y)-(v-y)*(s-x)<=eps);
 });
}
function checkSolid(parts,w){
 assert.ok(parts.length>1);
 for(const [i,p] of parts.entries()){
  checkShape(p,w);
  for(const q of parts.slice(0,i)){
   if(p.z+p.depth<=q.z+eps||q.z+q.depth<=p.z+eps)continue;
   assert.ok(separated(p,q)||separated(q,p),JSON.stringify([p,q]));
  }
 }
}
test('Реестр и различные формы без учёта цвета',()=>{
 assert.deepEqual(ids,variants);
 const signatures=ids.map(id=>{
  const h=house(example(id));
  return JSON.stringify(build(h,h.walls[id===107?3:0],id,{color:'#ffffff'}));
 });
 assert.equal(new Set(signatures).size,ids.length);
});
for(const id of variants)test('Позиция '+id+' · повтор, масштаб, сохранность и отказ',()=>{
 const h=house(example(id)),w=h.walls[id===107?3:0],before=structuredClone(h);
 const base=build(h,w,id);
 checkSolid(base,w);
 const repeated=house(example(id));
 assert.deepEqual(base,build(repeated,repeated.walls[w.index],id));
 for(const scale of [.75,1.25]){
  const parts=build(h,w,id,{scale,color:'#abcdef',material:null});
  checkSolid(parts,w);
  assert.ok(parts.every(p=>p.color==='#abcdef'));
  assert.notDeepEqual(parts.map(p=>[p.points,p.depth]),base.map(p=>[p.points,p.depth]));
 }
 assert.deepEqual(build(h,h.walls[1],id),[]);
 assert.deepEqual(h,before);
});
test('Веранда · обе двери, один экземпляр, свободный проход, экран',()=>{
 const h=house(bridge);
 for(const id of [94,96,97,107]){
  const parts=build(h,h.walls[3],id);
  checkSolid(parts,h.walls[3]);
  assert.ok(parts.every(p=>xs(p).every(x=>Math.abs(x-2.1)>.71)));
  assert.deepEqual(build(h,h.walls[5],id),[]);
 }
 const screened=house({...bridge,screens:[{deck:1,side:'left',near:0,far:2,height:2,inset:.2,thickness:.08}]});
 assert.deepEqual(build(screened,screened.walls[3],107),[]);
});
test('Вход и лестница свободны, даже при максимальном масштабе',()=>{
 const h=house({deck:'terrace',canopy:true});
 for(const id of [89,90,91,92,93,94,96,97]){
  const parts=build(h,h.walls[0],id,{scale:1.25});
  checkSolid(parts,h.walls[0]);
  assert.ok(parts.every(p=>Math.min(...ys(p))>=2||xs(p).every(x=>Math.abs(x-6)>=1)));
 }
 const narrow=house({deck:'none',canopy:true});
 for(const id of [89,91,94,97])assert.deepEqual(build(narrow,narrow.walls[0],id),[]);
});
test('fixed и keep, несовместимый навес, отсутствие площадки сверху',()=>{
 const h=house({}),fixed=h.walls.map(w=>w.openings);
 for(const c of [{fixed},{keep:[{wall:0,openings:fixed[0]}]}]){
  const locked=house(c);
  assert.ok(build(locked,locked.walls[0],89).length>0);
  for(const id of ids)assert.deepEqual(build(locked,locked.walls[0],id),build(h,h.walls[0],id));
  assert.deepEqual(locked.walls[0].openings,fixed[0]);
 }
 const bare=house({deck:'terrace'});
 for(const id of [89,101,102,107,106,108])assert.deepEqual(build(bare,bare.walls[0],id),[]);
 for(const id of [103,104])assert.deepEqual(build(h,h.walls[0],id),[]);
});
test('Второй порог смещён к торцу, стеклянная стена не помещается',()=>{
 const fixed=structuredClone(house(bridge).walls.map(w=>w.openings));
 fixed[5].find(o=>o.kind==='exit').u=3.65;
 const h=house({...bridge,fixed});
 assert.deepEqual(build(h,h.walls[3],107),[]);
 assert.deepEqual(h.walls[5].openings,fixed[5]);
});
test('Частичный навес · опоры касаются низа и остаются под кровлей',()=>{
 const h=house({deck:'terrace',canopy:true,coverRatio:.5});
 for(const id of [89,90,91,92,93]){
  const parts=build(h,h.walls[0],id);
  const reach=Math.max(...parts.map(p=>p.z+p.depth));
  assert.ok(Math.abs(reach-h.metrics.decks[0].coverDepth)<eps);
  assert.ok(Math.abs(Math.max(...parts.flatMap(ys))-(h.c.level-.38))<eps);
 }
});
function platformBox(p){
 const [x,y,z]=p.local??p.center,[a,b,c]=p.size.map(v=>v/2);
 return {points:[[x-a,y-b],[x+a,y-b],[x+a,y+b],[x-a,y+b]],z:z-c,depth:2*c};
}
test('Плиты, перила, ступени, навесы 2.0 и новые детали не занимают общий объём',()=>{
 const rear={wall:2,floor:1,u:6,span:4,projection:2,cover:true};
 for(const [wIndex,c] of [[0,{}],[0,{deck:'terrace'}],[3,bridge],[2,{plan:'bar',deck:'none',decks:[rear]}]]){
  const h=house(c),w=h.walls[wIndex];
  const boxes=h.platforms.filter(p=>(p.wall??0)===wIndex).map(platformBox);
  for(const id of ids)for(const p of build(h,w,id,{scale:1.25})){
   const deck=h.decks.find(d=>d.wall===wIndex&&d.base===w.openings[p.opening].b);
   assert.ok(p.z+p.depth<=deck.projection+eps);
   assert.ok(xs(p).every(x=>Math.abs(deck.u-x)<=deck.span/2+eps));
   for(const q of boxes){
    if(p.z+p.depth<=q.z+eps||q.z+q.depth<=p.z+eps)continue;
    assert.ok(separated(p,q)||separated(q,p),JSON.stringify({id,p,q}));
   }
  }
 }
});
test('Швы, вынос и стыки настила, примыкания углов парапета',()=>{
 const h=house({}),w=h.walls[0];
 for(const id of [98,99,100]){
  const parts=build(h,w,id).filter(p=>w.openings[p.opening].kind==='entry');
  const area=parts.reduce((sum,p)=>sum+(Math.max(...xs(p))-Math.min(...xs(p)))*p.depth,0);
  assert.ok(area>.85*h.c.projection*h.c.span&&area<h.c.projection*h.c.span);
  assert.equal(Math.min(...parts.flatMap(ys)),0);
 }
 const parapet=build(h,w,101);
 const sides=parapet.filter(p=>p.z===0),front=parapet.filter(p=>p.z>0);
 assert.ok(sides.length>=2&&front.length>=1);
 assert.ok(sides.every(p=>Math.abs(p.depth-front[0].z)<eps));
 assert.equal(Math.min(...front.flatMap(xs)),Math.min(...sides.flatMap(xs)));
 assert.equal(Math.max(...front.flatMap(xs)),Math.max(...sides.flatMap(xs)));
});
test('Палитра, стекло и отказы на соседнем окне',()=>{
 const h=house({}),w=h.walls[0];
 h.colors={trim:'#865432',glass:'#0099cc'};
 assert.ok(build(h,w,89).some(p=>p.color===h.colors.trim));
 assert.ok(build(h,w,97).some(p=>p.color===h.colors.glass));
 assert.ok(build(h,w,96).every(p=>p.color!==h.colors.glass));
 const window=w.openings[0];
 window.u=3.75;
 window.t=h.c.level-h.r.slab-.1;
 assert.deepEqual(build(h,w,102),[]);
 assert.deepEqual(build(h,w,97).filter(p=>p.opening===1),[]);
});
test('JSON из документации воспроизводит все строки таблицы',()=>{
 const md=readFileSync(new URL('../docs/hybrid/gf21/deck21.md',import.meta.url),'utf8');
 const input=JSON.parse(md.split('```json')[1].split('```')[0]);
 const houses=Object.fromEntries(Object.entries(input).map(([key,c])=>[key,house(c)]));
 const rows=[...md.matchAll(/^\| (\d+) \| ([ABC]) \|/gm)];
 assert.deepEqual(rows.map(row=>Number(row[1])),ids);
 for(const [,id,key] of rows){
  const h=houses[key];
  assert.ok(build(h,h.walls[key==='C'?3:0],Number(id)).length>0,id);
 }
 assert.ok(build(houses.D,houses.D.walls[0],89).length>0);
});
