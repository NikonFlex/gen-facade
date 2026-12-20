import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
const catalog=new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url);
const lib=JSON.parse(readFileSync(catalog));
const make=c=>geometryOnly(lib,{plan:'bar',deck:'none',...c});
const fixed=h=>h.walls.map(w=>w.openings);
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-8,x+' ≠ '+y);
const opening={kind:'window',width:1.6,u:2,b:.65,t:2.55,panes:2};
test('S1 · две створки по три стекла, оси прежние, смена обрамления не меняет стекло',()=>{
 const a=make(),b=make({fixed:fixed(a),grid:'thirds'}),c=make({fixed:fixed(a),grid:'thirds',casing:'board'});
 assert.deepEqual(fixed(a),fixed(c));
 assert.ok(b.metrics.glassArea<a.metrics.glassArea);
 near(b.metrics.glassArea,c.metrics.glassArea);
 let sum=0;
 for(const wall of c.metrics.details)for(const d of wall.items){
  if(d.kind!=='window'){assert.equal(d.cells.length,0);continue}
  assert.equal(d.cells.length,6);
  near(d.outer.width-d.inner.width,2*lib.casings.board.side);
  near(d.cells[0].ratio,d.cells[0].height/d.cells[0].width);
  near(d.cells.reduce((n,x)=>n+x.width*x.height,0),d.glass);
  sum+=d.glass;
 }
 near(sum,c.metrics.glassArea);
});
test('Чистое стекло учитывает пересечение стоек, переплёта и дополнительную подгонку комнаты',()=>{
 const a=make({grid:'fan',rooms:[{wall:1,floor:1,from:0,to:8,use:'living',floorArea:16,glassTarget:.20}]});
 near(a.metrics.rooms[0].glassToFloor,.20);
 const fixedRows=fixed(a);
 fixedRows[1]=[opening];
 const d=make({fixed:fixedRows,grid:'fan'}).metrics.details[1].items[0];
 near(d.glass,(1.6-.14-.05)*(1.9-.14-.05));
 assert.ok(d.cells[0].height>d.cells.at(-1).height);
});
test('Наружный габарит и остаток простенка считаются до отказа на широком декоре',()=>{
 const rows=fixed(make());
 rows[1]=[opening,{...opening,u:4}];
 const gap=make({fixed:rows,casing:'board'}).metrics.details[1].gaps[0];
 near(gap.before,.4);near(gap.after,.4-2*lib.casings.board.side);
 const custom=structuredClone(lib);
 custom.casings.board.side=.22;
 assert.throws(()=>geometryOnly(custom,{fixed:rows,plan:'bar',deck:'none',casing:'board'}),/обрамлен/i);
 assert.deepEqual(rows[1][0],opening);
});
test('Проверка выбранных профилей и шага делений',()=>{
 for(const bad of [{grid:'fake'},{casing:'fake'}])assert.throws(()=>make(bad),/обрамлен|переплёт/i);
 const copy=structuredClone(lib);
 copy.grids.thirds.cuts=[.6,.6];
 assert.throws(()=>geometryOnly(copy,{grid:'thirds'}),/переплёт/i);
});
test('При неизменном проёме верхняя доска упирается в навес, боковая в перила',()=>{
 const cfg={level:3,deck:'terrace',span:6,canopy:true,profile:'narrow'};
 const rows=fixed(make(cfg));
 const door=rows[0].find(o=>o.kind==='entry');
 rows[0]=[door,{...opening,t:2.58,u:4}];
 assert.doesNotThrow(()=>make({...cfg,fixed:rows}));
 assert.throws(()=>make({...cfg,fixed:rows,casing:'board'}),/навес/);
 const deck={deck:'balcony',span:6};
 const front=fixed(make(deck));
 front[0]=[...front[0].filter(o=>o.kind!=='window'),{...opening,u:2.09,b:3.85,t:5.7}];
 assert.doesNotThrow(()=>make({...deck,fixed:front}));
 assert.throws(()=>make({...deck,fixed:front,casing:'crown'}),/перила/);
});
test('Низкое окно с неразмещаемыми горизонтальными делениями даёт отказ',()=>{
 const rows=fixed(make());
 rows[1]=[{...opening,b:1,t:1.4}];
 assert.doesNotThrow(()=>make({fixed:rows}));
 assert.throws(()=>make({fixed:rows,grid:'thirds'}),/ячейк/);
});
test('При достижимом задании комнаты общий штраф не вытесняет вариант в допуске',()=>{
 const c={...structuredClone(lib.roomExample),seed:0,profile:'narrow',grid:'thirds',plan:'bar'};
 c.rooms[0].glassTarget=.30;
 const h=make({...c,deck:lib.defaults.deck});
 const accepted=h.choice.candidates.filter(v=>!v.rejection);
 assert.ok(accepted.some(v=>Math.abs(v.roomRatios[0]-.30)<.01));
 assert.ok(h.metrics.rooms[0].error<.01);
 const chosen=accepted.find(v=>v.name===h.choice.selected);
 assert.equal(chosen.outside,0);
 assert.ok(accepted.some(v=>v.score<chosen.score&&v.outside>0));
});
test('Внешняя кромка входит в зазор настила соседней стены двора',()=>{
 const cfg={plan:'court',decks:[{wall:4,floor:2,u:2.4,span:4,projection:2.5,cover:true}]};
 const rows=fixed(make(cfg));
 rows[3]=[{...opening,u:1.275,width:.99,b:3.58,t:5.75,panes:1}];
 assert.doesNotThrow(()=>make({...cfg,fixed:rows}));
 assert.throws(()=>make({...cfg,fixed:rows,casing:'crown'}),/соседн/);
 assert.doesNotThrow(()=>make({...cfg,casing:'crown'}));
});
test('Видимая ширина каждого стекла одинаковая, узкая щель даёт отказ',()=>{
 const rows=fixed(make());
 rows[1]=[{...opening,width:.50,panes:4}];
 assert.throws(()=>make({fixed:rows}),/ячейк/);
 rows[1][0].width=1.5;
 const cells=make({fixed:rows}).metrics.details[1].items[0].cells;
 for(const x of cells)near(x.width,cells[0].width);
});
