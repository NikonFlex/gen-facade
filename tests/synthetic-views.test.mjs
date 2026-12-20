import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {blockHit,screen} from '../tools/hybrid/fresh/synth/shade.mjs';
test('Нисходящий отрезок, препятствие за наблюдателем, касание в конце',()=>{
 const dir=[0,-4,4],p=[0,5,0];
 const box=z=>({center:[0,1.5,z],size:[1,3,1]});
 assert.ok(screen(box(3),dir,1)(p));
 assert.ok(!screen(box(5),dir,1)(p));
 const b={planes:[[0,0,6]],pts:[[-1,-5],[1,-5],[1,-4],[-1,-4]]};
 assert.ok(!blockHit(b,p,dir,1));
 assert.ok(blockHit(b,p,dir));
});
const sightlines={floor:1,partitions:[],tolerance:.1};
const base={plan:'bar',width:12,depth:8,grade:0,deck:'none',base:.45,sightlines};
const fixed=geometryOnly(lib,base).walls.map(w=>w.openings);
fixed[0]=[...fixed[0].filter(o=>o.kind==='entry'),{kind:'window',u:3,width:2,b:.4,t:2.5,panes:1}].sort((a,b)=>a.u-b.u);
const make=(v={},c={})=>geometryOnly(lib,{...base,fixed,...c,viewStudy:{wall:0,floor:1,eye:[3,2,1.5],observers:[[3,5,1.5],[6,1,1.5]],...v}}).metrics.views;
test('Прямая видимость, глухая дверь, штора сверху и неизвестный план',()=>{
 const r=make();
 assert.equal(r.observers[0].state,'clear');
 assert.equal(r.observers[1].state,'opaque');
 assert.equal(r.observers[0].through,'window');
 assert.equal(make({curtain:1}).observers[0].state,'curtain');
 assert.equal(make({curtain:.5,observers:[[3,2,.8]]}).observers[0].state,'clear');
 assert.equal(make({curtain:.5,observers:[[3,2,2]]}).observers[0].state,'curtain');
 assert.equal(make({},{sightlines:null}).observers[0].state,'unknown');
});
test('Перегородка, импост и выход через допустимую дверь',()=>{
 const via=top=>make({observers:[[3,2,.5]]},{sightlines:{...sightlines,partitions:[{a:[1,1],b:[5,1],doors:[{from:1,to:3,bottom:0,top}]}]}});
 assert.equal(via(1.2).observers[0].state,'partition');
 assert.equal(via(1.3).observers[0].state,'clear');
 const split=structuredClone(fixed);
 split[0][0].panes=2;
 assert.equal(make({},{fixed:split}).observers[0].state,'opaque');
});
test('Нельзя смотреть из-за контура или через другую стену',()=>{
 for(const v of [{eye:[3,9,1]},{floor:3},{wall:-1},{curtain:2},{deck:1},{observers:[[1,-2,1]]},{step:0}])
  assert.throws(()=>make(v),/Обзор/);
});
test('Второй этаж не просматривается сквозь окно первого и перекрытие',()=>{
 assert.equal(make({floor:2,eye:[3,3,1],observers:[[3,1,1]]},{sightlines:{...sightlines,floor:2}}).observers[0].state,'opaque');
});
test('Открытая терраса, закрытая штора и глухая входная дверь',()=>{
 const c=lib.viewExample,h=geometryOnly(lib,c),r=h.metrics.views;
 assert.ok(r.deck.area>0&&r.deck.area<24&&r.street.clear>0);
 const b=geometryOnly(lib,{...c,viewStudy:{...c.viewStudy,curtain:1},fixed:h.walls.map(w=>w.openings)}).metrics.views;
 assert.equal(b.deck.area,0);
 assert.equal(b.deck.open,r.deck.clear);
 assert.deepEqual(b.deck.door,r.deck.door);
 assert.equal(b.street.clear,0);
});
test('Ближний объект за стеклом, за наблюдателем, внутри объекта',()=>{
 const site={gate:8,depth:9,width:1,gateWidth:1.6,obstacles:[[2,4,4,5,2.6]]};
 assert.equal(make({observers:[[3,6,1.3]]},{site}).observers[0].state,'object');
 assert.equal(make({observers:[[3,3,1.3]]},{site}).observers[0].state,'clear');
 assert.throws(()=>make({observers:[[3,4.5,1.3]]},{site}),/Обзор/);
});
test('Стык крыла без плана остаётся неизвестным',()=>{
 const wings=[{wall:1,from:1,to:7,depth:3,floors:1,roof:'flat',rise:0}];
 const keep=[{wall:3,openings:[{kind:'window',u:4,width:2,b:.4,t:2.5,panes:1}]}];
 const viewStudy={wall:3,floor:1,eye:[4,13.5,1.5],observers:[[4,3,1.5]]};
 const result=partitions=>geometryOnly(lib,{...base,wings,keep,viewStudy,sightlines:{...sightlines,partitions}}).metrics.views;
 assert.equal(result(null).observers[0].state,'unknown');
 assert.equal(result([]).observers[0].state,'partition');
});
test('Точки вдоль построенного пути и стеклянная дверь веранды',()=>{
 const h=geometryOnly(lib,{...lib.siteExample,sightlines,viewStudy:{wall:0,floor:1,eye:[3,2,1.5],observers:'approach'}});
 assert.equal(h.metrics.views.street.total,h.metrics.approach.yard.length);
 const c=lib.verandaExample;
 for(const wall of [3,5]){
  const d=geometryOnly(lib,{...c,sightlines,viewStudy:{wall,floor:1,eye:[wall===3?2.1:3.3,1,1.55],deck:1}}).metrics.views.deck;
  assert.ok(d.exit>0&&d.door.kind==='exit');
 }
});
