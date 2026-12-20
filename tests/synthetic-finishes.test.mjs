import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {generate,sheet,wallImage} from '../tools/hybrid/fresh/synth/core.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const brick={svg:'<pattern id="brick" width=".3" height=".1"><rect fill="#aaaaaa"/></pattern>',color:'#aaaaaa'};
lib.materials={brick,slats:brick,wood:{},plaster:{}};
lib.themes=[{colors:{main:'#ffffff',roof:'#000000',trim:'#ff0000',accent:'#555555',plinth:'#999999'},accent_trim:'#994411'}];
const make=c=>generate(lib,{plan:'bar',theme:0,material:'brick',deck:'none',...c});
const zone={wall:0,from:0,to:12,bottom:0,top:3.2,role:'accent',material:'brick'};
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-7,a+' != '+b);
test('D71 · те же проёмы, две краски одного рисунка и контроль без рисунка',()=>{
 const a=make(),b=make({bands:[zone],fixed:a.walls.map(w=>w.openings)}),c=make({bands:[zone],texture:false});
 assert.deepEqual(a.walls,b.walls);
 assert.deepEqual(c.walls,b.walls);
 const f=b.metrics.finishes,z=f.zones[0];
 close(z.area,12*3.2-b.walls[0].openings.filter(o=>o.b<3.2).reduce((s,o)=>s+o.width*(o.t-o.b),0));
 close(f.roof.lightness,-1);
 assert.ok(f.trim.delta>.45&&f.trim.delta<.46);
 for(const svg of [sheet(b),wallImage(b,b.walls[0])]){
  assert.equal(new Set([...svg.matchAll(/<pattern id="([^"]+)"/g)].map(m=>m[1])).size,2);
  assert.match(svg,/#555555/);
 }
 assert.doesNotMatch(sheet(c),/<pattern/);
 assert.equal(c.metrics.finishes.area,f.area);
});
test('D71 · полоса за дверью, дробная площадь и концы',()=>{
 const z={...zone,from:5,to:7,top:1},f=make({bands:[z]}).metrics.finishes;
 close(f.zones[0].area,2-lib.rules.door);
 assert.equal(f.zones[0].behind.length,1);
 assert.deepEqual(f.zones[0].ends,['field','field']);
 const edge=6-lib.rules.door/2;
 assert.deepEqual(make({bands:[{...z,from:0,to:edge}]}).metrics.finishes.zones[0].ends,['corner','opening']);
});
test('D71 · не рисовать по внутреннему контакту и не скрывать конфликт полос',()=>{
 const h=make({...lib.wingExample,bands:[{...zone,wall:1,to:9}]});
 close(h.metrics.finishes.zones[0].gross,2*3.2);
 for(const bands of [[zone,zone],[{...zone,role:'unknown'}],[{...zone,material:'bogus'}],[{...zone,wall:9}],[{...zone,from:5.8,to:6.2,top:1}],[{...zone,to:15}]]){
  assert.throws(()=>make({bands}),/отделк/);
 }
});
test('D71 · обмер фронтона и среза ската на произвольной высоте',()=>{
 const wing={wall:1,from:1,to:7,depth:3,floors:1,roof:'gable',rise:1.5};
 const bands=[{...zone,from:4,to:8,top:8.4},{...zone,wall:1,to:8,bottom:3.2,top:3.95}];
 const f=make({bands,wings:[wing]}).metrics.finishes;
 close(f.zones[0].gross,4*(6.4+2-1/3));
 close(f.zones[1].gross,8*.75-(6+3)*.75/2);
});
test('D71 · по фактической границе окна выбираем палитру с заданным контрастом',()=>{
 const themes=[...lib.themes,{colors:{...lib.themes[0].colors,trim:'#555555'},accent_trim:'#994411'}];
 const h=generate({...lib,themes},{theme:0,finish:'base',floors:1,roof:'flat',deck:'none',paletteTarget:{trim:0}});
 const p=h.metrics.finishes.palette;
 assert.equal(p.selected,1);
 close(p.candidates[1].trim,0);
 assert.ok(p.candidates[0].trim>0);
 assert.equal(h.colors.trim,'#555555');
 assert.deepEqual(h.walls,make({plan:'cut',floors:1,roof:'flat'}).walls);
 for(const paletteTarget of [{},{trim:-1},{roof:'low'},{trim:0,other:99}])assert.throws(()=>make({paletteTarget}),/контраст/);
});
test('D71 · автоматическая вставка охватывает широкое окно, стык не теряет откос',()=>{
 for(const profile of ['wide','band']){
  const h=make({profile,finish:'entry'});
  assert.ok(!h.metrics.finishes.zones[0].ends.includes('inside'));
 }
 const h=make(),w=h.walls[0],idx=w.openings.findIndex(o=>o.kind==='window'&&o.b<3),o=w.openings[idx];
 const bands=[{...zone,to:o.u-o.width/2-1e-12}];
 const report=make({bands,fixed:h.walls.map(w=>w.openings)}).metrics.finishes.walls[0];
 close(report.borders[idx].parts[0],o.t-o.b);
});
test('Видимая отделка вычитает обрамление по обеим сторонам стыка без повторного вычета углов',()=>{
 const rows=make().walls.map(w=>w.openings);
 const o={kind:'window',width:1.5,b:.8,t:2.4,u:3,panes:2};
 rows[1]=[o];
 const bands=[{...zone,wall:1,to:o.u,top:3}];
 for(const casing of ['plain','board','crown']){
  const h=make({bands,casing,fixed:rows});
  const w=h.metrics.finishes.walls[1],s=lib.casings[casing],a=h.metrics.details[1].items[0].outer;
  const trim=s.side?(a.width*(a.t-a.b)-o.width*(o.t-o.b)):a.width*.055;
  close(w.zones[0].area-w.zones[0].exposed,trim/2);
  close(w.visible.main+w.zones[0].exposed+trim,w.area);
  const border=w.visible.borders[0];
  close(border.main,border.parts[0]);
  close(border.main,a.width+a.t-a.b);
 }
});
test('Входная вставка учитывает наружную ширину надоконной доски',()=>{
 const h=make({profile:'band',finish:'entry',casing:'crown'}),w=h.metrics.finishes.walls[0];
 for(const p of w.zones[0].behind)close(w.visible.borders[p.index].main,0);
});
