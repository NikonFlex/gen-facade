import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {generate,wallImage} from '../tools/hybrid/fresh/synth/core.mjs';
import {collect,applied} from '../tools/hybrid/fresh/synth/gallery21.mjs';

const src=new URL('../tools/hybrid/fresh/synth/',import.meta.url);
const lib=JSON.parse(readFileSync(new URL('library.json',src)));
lib.materials={slats:{}};
lib.themes=[{colors:{main:'#e2ded1',roof:'#333333',trim:'#ffffff',accent:'#555555',plinth:'#999999'},accent_trim:'#ffffff'}];
const legacy={generate,wallImage};
const available21=[5,9,10,37,60,74,133,144,145];
function fixture(change=()=>{}){
 return {available21,wallImage,generate(lib,{decor,...c}){
  const h=generate(lib,c);
  if(!decor)return h;
  h.c.decor=decor;
  const ids=decor.items.filter(id=>id<144).slice(0,decor.density*2);
  h.decor={parts:ids.map(id=>({id,wall:0})),effects:{},log:[]};
  for(const id of decor.items){
   if(id>=144)h.decor.log.push({id,status:'applied',wall:null,count:1});
   else if(!ids.includes(id))h.decor.log.push({id,status:'skip',reason:'лимит',wall:0});
  }
  if(decor.items.includes(145))h.decor.effects.time='evening';
  change(h);
  return h;
 },elevation21(h,w){
  const svg=wallImage(h,w);
  const marks=h.decor?.parts.map(p=>'<circle r=".2" cx="'+p.id/15+'"/>').join('');
  return marks?svg.replace('</svg>',marks+'</svg>'):svg;
 }};
}
test('Позиции из призм и подтверждённых эффектов, без пропусков и ложных applied',()=>{
 assert.deepEqual(applied({parts:[{id:5},{id:5}],log:[
  {id:37,status:'applied',wall:0},{id:120,status:'skip',wall:null},
  {id:145,status:'applied',wall:null,count:1}
 ]}),[5,145]);
});
test('2.0 · ограниченная серия, разные планы и точный повтор без декора',()=>{
 const images=new Map();
 const data=collect(lib,{engine:legacy,limit:8,save:(file,svg)=>images.set(file,svg)});
 assert.equal(data.cards.length,8);
 assert.deepEqual(collect(lib,{engine:legacy,limit:8}),data);
 assert.equal(images.size,8);
 assert.ok(data.diversity.plans>1);
 assert.equal(data.missing.pairs,250);
 assert.equal(data.missing.levels,5);
 for(const card of data.cards){
  const h=generate(lib,card.c);
  assert.equal(images.get(card.image),wallImage(h,h.walls[0]));
  assert.ok(card.id.startsWith('gf21-'));
 }
});
test('2.1 · пять реальных уровней, один вход, вечер, пары и разнообразие',()=>{
 const engine=fixture(),images=new Map();
 const data=collect(lib,{engine,limit:24,save:(file,svg)=>images.set(file,svg)});
 const levels=data.cards.filter(x=>x.groups.includes('levels'));
 assert.deepEqual(levels.map(x=>x.c.decor.density),[0,1,2,3,4]);
 assert.equal(new Set(levels.map(x=>JSON.stringify(x.c.decor.items))).size,1);
 assert.equal(new Set(levels.map(x=>x.ids.join())).size,5);
 assert.ok(levels[1].skips.some(x=>x.reason==='лимит'));
 assert.equal(data.diversity.views,24);
 assert.ok(data.counts.evening>0);
 assert.ok(data.counts.pairs>0);
 for(const x of data.cards.filter(x=>x.before)){
  const {decor,...base}=x.c,h=engine.generate(lib,base);
  const {decor:unused,...original}=x.before.c;
  assert.deepEqual(original,base);
  assert.equal(images.get(x.before.image),wallImage(h,h.walls[0]));
  assert.notEqual(images.get(x.image),images.get(x.before.image));
 }
});
test('Не выдаём разные окна и настройки за пару или серию',()=>{
 for(const change of [h=>h.walls.at(-1).openings.push({u:1}),h=>h.c.seed++]){
  const data=collect(lib,{engine:fixture(change),limit:8});
  assert.equal(data.counts.pairs,0);
  assert.equal(data.counts.levels,0);
 }
});
test('Смена только числа в запросе не даёт пяти уровней',()=>{
 const engine=fixture(h=>h.decor.parts=[{id:5,wall:0}]);
 assert.equal(collect(lib,{engine,limit:6}).counts.levels,0);
});
test('CLI пишет только новую папку и не перезаписывает готовую',t=>{
 const dir=mkdtempSync(join(tmpdir(),'gf839-test-'));
 t.after(()=>rmSync(dir,{recursive:true,force:true}));
 const file=join(dir,'catalog.json'),out=join(dir,'gallery');
 writeFileSync(file,JSON.stringify(lib));
 const run=()=>execFileSync(process.execPath,[fileURLToPath(new URL('gallery21.mjs',src)),file,out,'3'],{stdio:'pipe'});
 run();
 const data=JSON.parse(readFileSync(join(out,'manifest.json')));
 assert.equal(data.cards.length,3);
 assert.match(readFileSync(join(out,'index.html'),'utf8'),/\.\.\/index.html#input=/);
 for(const x of data.cards)assert.match(readFileSync(join(out,x.image),'utf8'),/^<svg/);
 assert.throws(run,/новую папку/);
});
test('Вечер требует подтверждённого эффекта и фактического времени, есть редкие ID',()=>{
 const engine=fixture(h=>{h.decor.effects.time='day'});
 engine.available21=[133,144,145];
 const data=collect(lib,{engine,limit:4});
 assert.equal(data.counts.evening,0);
 assert.ok(data.diversity.positions.includes(145));
 assert.deepEqual(data.available,[133,144,145]);
});
test('Одинаковые ID при росте числа реальных деталей дают разные уровни',()=>{
 const engine=fixture(h=>{
  h.decor.parts=Array.from({length:h.c.decor.density},(_,key)=>({id:5,wall:0,key}));
 });
 const data=collect(lib,{engine,limit:5});
 assert.equal(data.counts.levels,5);
 assert.deepEqual(data.cards.map(x=>x.partCount),[0,1,2,3,4]);
});
test('Обоснованные профили на одном доме и отказ при недоступном ID',()=>{
 const styles=[{name:'А',source:'gf#837 fixture',items:[37,60]},
  {name:'Б',source:'gf#837 fixture',items:[9,10]},
  {name:'В',source:'gf#837 fixture',items:[999]},
  {name:'Г',items:[5]}];
 const data=collect({...lib,gallery21:{styles}},{engine:fixture(),limit:10});
 const series=data.cards.filter(x=>x.groups.includes('styles'));
 assert.deepEqual(series.map(x=>x.style.name),['А','Б']);
 assert.equal(series[0].geometry,series[1].geometry);
 assert.equal(data.rejections['unsupported-style'],2);
});
test('Изменение только SVG без прироста деталей не создаёт серию',()=>{
 const engine=fixture(h=>h.decor.parts=[{id:5,wall:0}]);
 engine.elevation21=(h,w)=>wallImage(h,w).replace('<svg ','<svg data-level="'+h.c.decor?.density+'" ');
 const data=collect(lib,{engine,limit:5});
 assert.equal(data.counts.levels,0);
});
test('Галерея не использует контрольный план каталога',()=>{
 const data=collect(lib,{engine:legacy,limit:10});
 assert.ok(data.cards.every(x=>x.c.plan!==lib.holdout));
 assert.ok(data.cards.some(x=>x.c.points));
});
test('Комплексная подборка требует подтверждения всех запрошенных ID',()=>{
 const engine=fixture(h=>{h.decor.parts=h.decor.parts.filter(x=>x.id!==37)});
 const data=collect(lib,{engine,limit:16});
 for(const x of data.cards.filter(x=>x.groups.includes('complex'))){
  assert.ok(x.c.decor.items.every(id=>x.ids.includes(id)));
 }
 assert.ok(data.cards.some(x=>x.c.decor.items.includes(37)&&!x.groups.includes('complex')));
});
test('Лимиты и пересечения коллекций в памяти на одном макете, без записи SVG',()=>{
 const house=generate(lib,{plan:'bar',theme:0,texture:false,deck:'none',grade:0});
 const engine={available21,generate(lib,{seed,decor}){
  const c={...house.c,seed};
  if(!decor)return {...house,c};
  c.decor=decor;
  const ids=decor.items.slice(0,2*decor.density);
  const parts=ids.filter(id=>id<144).map(id=>({id,wall:0}));
  const log=ids.filter(id=>id>=144).map(id=>({id,wall:null,count:1,status:'applied'}));
  return {...house,c,decor:{parts,log,effects:{time:ids.includes(145)?'evening':'day'}}};
 },elevation21(h){
  const ids=applied(h.decor);
  return '<svg><text>'+[h.c.seed,...ids].join(' ')+'</text></svg>';
 }};
 const data=collect(lib,{engine});
 assert.deepEqual(data.counts,{all:1000,pairs:250,levels:5,styles:0,simple:50,rich:50,complex:50,evening:30});
 assert.equal(data.diversity.geometry,1);
 assert.equal(new Set(data.cards.map(x=>x.id)).size,1000);
 assert.equal(new Set(data.cards.filter(x=>x.before).map(x=>x.before.image)).size,250);
 assert.ok(data.cards.some(x=>x.groups.includes('rich')&&x.groups.includes('complex')));
});
test('2.1 · прикладная матрица учитывает надстройку в отдельной сетке',()=>{
 assert.deepEqual(applied({parts:[],log:[{id:124,wall:null,count:1,status:'applied'}],rooftop:{id:124,solids:[{}]}}),[124]);
});
test('2.1 · один дом с крытой и открытой площадками поддерживает все отличающиеся наборы',async()=>{
 const {profiles21}=await import('../tools/hybrid/fresh/synth/styles21.mjs');
 const styles=profiles21.map(p=>({name:p.label,items:p.items,source:String(p.id)}));
 const data=collect({...lib,gallery21:{styles}},{limit:5+styles.length});
 assert.equal(data.counts.styles,new Set(styles.map(p=>p.items.join())).size);
});
test('2.1 · видимость рельефа в двух сериях на общей контрастной палитре',()=>{
 const dark=lib.themes[0];
 const light={...dark,colors:{...dark.colors,main:'#f2f2ee',trim:'#242629'}};
 const styles=[{name:'Пример',source:'gf#837 fixture',items:[37,60]}];
 const data=collect({...lib,themes:[dark,light,dark],gallery21:{styles}},{engine:fixture(),limit:7});
 const rows=data.cards.filter(x=>x.groups.some(g=>['levels','styles'].includes(g)));
 assert.equal(rows.length,6);
 assert.ok(rows.every(x=>x.c.theme===1));
});
