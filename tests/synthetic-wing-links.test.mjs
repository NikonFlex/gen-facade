import {test} from 'node:test';
import assert from 'node:assert/strict';
import {wingLinks,compareWingLinks} from '../tools/hybrid/fresh/synth/wing-links.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';

const close=(a,b,eps=1e-8)=>assert.ok(Math.abs(a-b)<eps,a+' != '+b);
const near=(list,expected)=>assert.deepEqual(list.map(x=>+x.toFixed(6)),expected);
const base={plan:'bar',width:12,depth:8,deck:'none',roof:'flat',grade:0,floors:2};
const side={wall:1,from:1,to:7,depth:4,floors:1,roof:'flat',rise:0};
const door=(from,to,b=0,t=2.2)=>({from,to,bottom:b,top:t});
const sight=(joins=[],floor=1)=>({floor,tolerance:.01,partitions:[],joins});
const build=(input={})=>geometryOnly(lib,{...base,...input});

test('Этажи, несколько крыльев и разная этажность',()=>{
 const wings=[
  {wall:1,from:1,to:4,depth:3,floors:2,roof:'flat',rise:0},
  {wall:2,from:3,to:7,depth:3,floors:1,roof:'flat',rise:0},
 ];
 const cfg={...base,floors:3,wings};
 const a=build({...cfg,sightlines:sight([
  {wall:1,doors:[door(.5,1.7)]},
  {wall:2,doors:[door(.5,1.4),door(2,3)]},
 ])});
 const r=wingLinks(a);
 assert.equal(r.floors.length,3);
 const f1=r.floors[0];
 assert.equal(f1.floor,1);
 assert.equal(f1.known,true);
 assert.equal(f1.joins.length,2);
 const [j1,j2]=f1.joins;
 assert.deepEqual([j1.wall,j1.block,j1.present,j1.known,j1.count],[1,1,true,true,1]);
 assert.deepEqual(j1.widths,[1.2]);
 close(j1.totalWidth,1.2);
 assert.deepEqual([j2.wall,j2.block,j2.present,j2.known,j2.count],[2,2,true,true,2]);
 near(j2.widths,[.9,1]);
 close(j2.totalWidth,1.9);
 assert.equal(f1.count,3);
 near(f1.widths,[1.2,.9,1]);
 close(f1.totalWidth,3.1);
 for(const f of r.floors.slice(1)){
  assert.equal(f.known,false);
  assert.equal(f.count,null);
  assert.equal(f.widths,null);
  assert.equal(f.totalWidth,null);
  for(const j of f.joins){assert.equal(j.known,false);assert.equal(j.count,null);assert.equal(j.widths,null);}
 }
 const fixed=a.walls.map(w=>w.openings);
 const b=build({...cfg,sightlines:sight([
  {wall:1,doors:[door(.5,1.4),door(2,3)]},
 ],2),fixed,roles:a.brief.roles});
 const r2=wingLinks(b);
 const f2=r2.floors[1];
 assert.equal(f2.known,true);
 assert.equal(f2.joins.length,2);
 const [p1,p2]=f2.joins;
 assert.deepEqual([p1.present,p1.known,p1.count],[true,true,2]);
 close(p1.totalWidth,1.9);
 assert.deepEqual([p2.present,p2.known,p2.count],[false,false,null]);
 assert.equal(f2.count,2);
 close(f2.totalWidth,1.9);
 assert.equal(r2.floors[0].known,false);
 assert.equal(r2.floors[2].known,false);
});

test('Параллельные проходы, порог высоты, минимальная ширина, высокие пороги и низкие проёмы',()=>{
 const doors=[
  door(.3,1.7),
  door(1.9,3.1,.5,2.6),
  door(3.3,4.5,0,1.2),
  door(4.7,5.2),
  door(5.3,5.9,0,1.8),
 ];
 const h=build({wings:[side],sightlines:sight([{wall:1,doors}])});
 const r=wingLinks(h),j=r.floors[0].joins[0];
 assert.equal(j.count,1);
 assert.deepEqual(j.widths,[1.4]);
 close(j.totalWidth,1.4);
 assert.equal(j.passages.length,1);
 assert.equal(j.highThresholds.length,1);
 close(j.highThresholds[0].width,1.2);
 assert.equal(j.lowOpenings.length,2);
 near(j.lowOpenings.map(x=>x.width),[1.2,.6]);
 assert.equal(j.narrow.length,1);
 close(j.narrow[0].width,.5);
 assert.deepEqual(j.windows,[]);
 assert.equal(j.blank,false);
 assert.equal(r.minHeight,1.9);
 assert.equal(r.minWidth,.6);
 const custom=wingLinks(h,{minHeight:1.8});
 const c=custom.floors[0].joins[0];
 assert.equal(c.count,2);
 near(c.widths,[1.4,.6]);
 close(c.totalWidth,2);
 assert.equal(c.lowOpenings.length,1);
 assert.equal(c.narrow.length,1);
 const numeric=wingLinks(h,1.8);
 assert.equal(numeric.floors[0].joins[0].count,2);
 assert.equal(wingLinks(h,{minWidth:.4}).floors[0].joins[0].narrow.length,0);
 assert.throws(()=>wingLinks(h,{minHeight:0}),/Крылья/);
 assert.throws(()=>wingLinks(h,{minWidth:-1}),/Крылья/);
});

test('Фиксированные окна, глухой стык и неизвестный план',()=>{
 const cfg={...base,wings:[side]};
 const linked=build({...cfg,sightlines:sight([{wall:1,doors:[door(.8,2)]}])});
 const rows=linked.walls.map(w=>w.openings);
 const fixed=build({...cfg,sightlines:linked.c.sightlines,fixed:rows,roles:linked.brief.roles});
 assert.ok(linked.metrics.windows>0);
 assert.deepEqual(wingLinks(fixed),wingLinks(linked));
 const fj=wingLinks(fixed).floors[0].joins[0];
 assert.equal(fj.count,1);
 assert.ok(fj.windows.every(w=>w.kind==='window'));
 for(const plan of [sight([]),sight([{wall:1,doors:[]}])]){
  const h=build({...cfg,sightlines:plan});
  const j=wingLinks(h).floors[0].joins[0];
  assert.equal(j.known,true);
  assert.equal(j.blank,true);
  assert.equal(j.count,0);
  assert.equal(j.totalWidth,0);
  assert.deepEqual(j.passages,[]);
  assert.deepEqual(j.widths,[]);
 }
 for(const sightlines of [null,{floor:1,tolerance:.01,partitions:null}]){
  const h=build({...cfg,sightlines});
  const r=wingLinks(h),f=r.floors[0],j=f.joins[0];
  assert.equal(f.known,false);
  assert.equal(f.count,null);
  assert.equal(f.totalWidth,null);
  assert.equal(j.known,false);
  assert.equal(j.blank,null);
  assert.equal(j.count,null);
  assert.equal(j.widths,null);
  assert.equal(j.passages,null);
  assert.equal(j.windows,null);
  assert.equal(j.highThresholds,null);
  assert.equal(j.lowOpenings,null);
 }
 const other=build({...cfg,sightlines:sight([],2)});
 assert.equal(wingLinks(other).floors[0].known,false);
 assert.equal(wingLinks(other).floors[0].joins[0].count,null);
});

 const wings=[
  {wall:2,from:1,to:3,depth:4,floors:1,roof:'flat',rise:0},
  {wall:6,from:.5,to:2.5,depth:4,floors:1,roof:'flat',rise:0},
 ];
 const deck={wall:11,across:10,u:2.5,floor:1,span:2,cover:false};
test('Сквозная веранда между разными блоками, но не внутри блока и не обычная площадка',()=>{
 const cfg={...base,plan:'court',width:12,depth:10,wings,decks:[deck]};
 const h=build(cfg);
 const r=wingLinks(h);
 assert.equal(r.external.count,1);
 assert.equal(r.external.links.length,1);
 const link=r.external.links[0];
 assert.equal(link.floor,1);
 assert.deepEqual(link.blocks.slice().sort(),[1,2]);
 assert.deepEqual([link.wall,link.across],[11,10]);
 assert.equal(link.span,2);
 assert.ok(link.doors.length===2);
 close(link.width,link.doors[0].width);
 const plain=wingLinks(build({wings:[side]}));
 assert.equal(plain.external.count,0);
 const same=wingLinks(geometryOnly(lib,lib.verandaExample));
 assert.equal(same.external.count,0);
});

test('Сравнение состояний: дельты по известным этажам, неизвестное null, внешние связи',()=>{
 const cfg={...base,wings:[side]};
 const before=build({...cfg,sightlines:sight([{wall:1,doors:[door(.8,2)]}])});
 const rows=before.walls.map(w=>w.openings);
 const after=build({...cfg,sightlines:sight([{wall:1,doors:[door(.8,1.8),door(2.1,3.3)]}]),fixed:rows,roles:before.brief.roles});
 const c=compareWingLinks(before,after);
 const f1=c.floors.find(f=>f.floor===1);
 assert.equal(f1.known,true);
 assert.equal(f1.before,1);
 assert.equal(f1.after,2);
 assert.equal(f1.delta,1);
 close(f1.beforeWidth,1.2);
 close(f1.afterWidth,1.2+1);
 close(f1.widthDelta,1);
 assert.equal(f1.joins[0].delta,1);
 assert.equal(c.comparable.delta,1);
 close(c.comparable.widthDelta,1);
 assert.equal(c.total.delta,1);
 const unknown=compareWingLinks(before,after,{minHeight:3});
 assert.equal(unknown.floors.find(f=>f.floor===1).delta,0);
 const oneSided=compareWingLinks(before,{...after,walls:after.walls});
 assert.equal(typeof oneSided.comparable.delta,'number');
 const nextFloor=build({...cfg,sightlines:sight([],2)});
 const shifted=compareWingLinks(before,nextFloor);
 assert.equal(shifted.floors.find(f=>f.floor===1).delta,null);
 assert.equal(shifted.floors.find(f=>f.floor===1).known,false);
 assert.equal(shifted.comparable.floors.length,0);
 assert.equal(shifted.total.delta,null);
 const vcfg={...base,plan:'court',width:12,depth:10,wings};
 const noDeck=build(vcfg),withDeck=build({...vcfg,decks:[deck]});
 const ext=compareWingLinks(noDeck,withDeck);
 assert.equal(ext.external.before,0);
 assert.equal(ext.external.after,1);
 assert.equal(ext.external.delta,1);
});

test('Отказ сравнения при смене контура, крыла или неверных данных',()=>{
 const cfg={...base,wings:[side],sightlines:sight([{wall:1,doors:[door(.8,2)]}])};
 const h=build(cfg);
 const fixed=h.walls.map(w=>w.openings);
 assert.throws(()=>compareWingLinks(h,build({...cfg,width:13})),/контур|крыл/i);
 assert.throws(()=>compareWingLinks(h,build({...base,plan:'court',width:12,depth:10,wings:[side],sightlines:cfg.sightlines})),/контур|крыл/i);
 assert.throws(()=>compareWingLinks(h,build({...cfg,wings:[{...side,from:2}]})),/контур|крыл/i);
 assert.throws(()=>compareWingLinks(h,build({...cfg,floors:3,wings:[{...side,floors:2}]})),/контур|крыл/i);
 assert.throws(()=>compareWingLinks(h,build({...cfg,wings:[]})),/контур|крыл/i);
 assert.throws(()=>compareWingLinks(h,null),/Крылья/);
 assert.throws(()=>compareWingLinks(h,{}),/Крылья/);
});
