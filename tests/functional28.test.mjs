import {validateDetails} from '../tools/hybrid/fresh/synth/details.mjs';
import {readFileSync} from 'node:fs';
import {test,assert,lib as base} from './gf21-fixtures.mjs';
import {generate,sheet,elevation21} from '../tools/hybrid/fresh/synth/core.mjs';
import inputs from './functional28.json' with {type:'json'};

const lib=process.env.GF24?JSON.parse(readFileSync(process.env.GF24+'/catalog.json')):
 {...base,materials:{slats:{},panel_grid:{},siding_narrow:{},siding_wide:{},stone:{}},themes:Array(16).fill({colors:{
 main:'#eeeeee',trim:'#221122',accent:'#994422',plinth:'#443333',roof:'#333333'}})};
const make=c=>generate(lib,c);
const source=inputs.secondLight;
const [win]=source.keep[0].openings;
const build=(patch={},extra=[],settings={})=>make({...source,...settings,
 keep:[{wall:2,openings:[{...win,...patch},...extra]}]});
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-8,a+' != '+b);

test('Один вырез и общая рама в SVG и сцене, повтор fixed, площади по этажам',()=>{
 const h=make(source),w=h.walls[2],m=h.metrics.walls[2];
 assert.deepEqual(w.openings,[win]);
 const parts=h.decor.parts.filter(p=>p.wall===2);
 assert.deepEqual(parts.filter(p=>p.cut).map(p=>p.cut),[[[4.8,.6],[7.2,.6],[7.2,5.8],[4.8,5.8]]]);
 const glass=parts.filter(p=>p.glass);
 assert.equal(glass.length,2);
 for(const p of glass){
  assert.ok(p.points[0][1]<1&&p.points[2][1]>5&&p.depth>0);
  assert.ok(sheet(h).includes(p.key)&&elevation21(h,w).includes(p.key));
 }
 assert.equal(m.windows,1);
 near(m.windowArea,12.48);
 near(m.glassArea,h.metrics.details[2].items[0].glass);
 near(h.decor.glassArea,m.glassArea);
 for(const row of m.levels)near(row.windowArea,6.24);
 const fixed=h.walls.map(w=>w.openings);
 assert.equal(sheet(make({...source,keep:[],fixed})),sheet(h));
});
test('Второй свет не разрешает произвольное пересечение перекрытия',()=>{
 assert.throws(()=>build({doubleHeight:false}),/перекрытие/);
 for(const patch of [{doubleHeight:1},{kind:'exit'},{b:3.3},{t:2.9},{t:6.3}])
  assert.throws(()=>build(patch),/свет|карниз/);
 assert.throws(()=>build({},[],{floors:1}),/свет/);
 assert.throws(()=>build({},[{kind:'window',u:6,b:4,t:5,width:1,panes:1}]),/простенок/);
 for(const floor of [1,2]){
  const decks=[{wall:2,u:6,span:6,projection:2,floor,cover:floor===1}];
  const b=(floor-1)*3.2;
  assert.throws(()=>build({},[{kind:'exit',u:8.2,width:1,b,t:b+2.42,panes:1}],{decks}),floor===1?/авес/:/плит/);
 }
});
test('Студия воспроизводит все функциональные входы',()=>{
 const houses={};
 for(const [name,input] of Object.entries(inputs)){
  const h=houses[name]=make(input);
  const svg=sheet(h);
  assert.doesNotMatch(svg,/NaN|undefined|Infinity/);
  for(const id of input.decor?.required??[])assert.ok(h.decor.log.some(r=>r.id===id&&r.status==='applied'));
 }
 assert.ok(houses.garage.decor.parts.some(p=>p.kind==='garage_door'&&p.cut));
 assert.equal(houses.veranda.decks[1].across,5);
 const niche=houses.loggia.metrics.recesses[1].items[0];
 assert.equal(niche.doors[0].deck,1);
 assert.ok(houses.loggia.decks[1].projection<=niche.depth);
 assert.equal(houses.balcony.decks[1].floor,2);
 assert.equal(houses.terrace.decks[0].projection,2);
 assert.notDeepEqual(houses.scaleSmall.decor.parts[0].points,houses.scaleLarge.decor.parts[0].points);
 assert.deepEqual(houses.narrow.walls,houses.wide.walls);
 assert.deepEqual(houses.day.walls,houses.night.walls);
 assert.equal(houses.night.decor.effects.time,'night');
 if(process.env.GF24){
  assert.match(sheet(houses.narrow),/scale\(0.01\)" width="10.2"/);
  assert.match(sheet(houses.wide),/scale\(0.01\)" width="20.3"/);
 }
 assert.equal(houses.lighting.decor.effects.intensity,2);
 if(process.env.GF24)assert.match(sheet(houses.seams),/url\(#paint-panel_grid-/);
});

test('Лоджия требует боковых стен, полного покрытия и размещения внутри углубления',()=>{
 const input=inputs.loggia;
 const m=make(input).metrics.decks[1];
 assert.equal(m.loggia,true);
 near(m.coveredArea,m.area);
 for(const patch of [{projection:2.1},{wall:0},{cover:false},{floor:1}])
  assert.throws(()=>make({...input,decks:[{...input.decks[0],...patch}]}),/оджи/);
});

test('Поперечина на стыке, свет и несколько двусветных окон',()=>{
 const h=build({u:3},[{...win,u:9}],{grid:'half',decor:{required:[144]}});
 const m=h.metrics.walls[2];
 assert.equal(m.windows,2);
 near(m.glassArea,h.metrics.details[2].items[0].glass*2);
 near(m.levels[0].glassArea,m.glassArea/2);
 assert.equal(h.decor.parts.filter(p=>p.cut).length,2);
 assert.equal(h.decor.parts.filter(p=>p.glass&&p.color==='#ffda96').length,8);
});

test('Пояс прерывается по краям окна, конфликт с деталью на проёме объяснён',()=>{
 const decor=id=>build({},[],{decor:{wall:2,required:[id]}});
 const belt=decor(10).decor.parts.filter(p=>p.id===10);
 assert.ok(belt.length>0);
 for(const p of belt)assert.ok(p.points.every(([x])=>x<=4.8)||p.points.every(([x])=>x>=7.2));
 assert.throws(()=>decor(44),/Второй свет.*gf21-44/);
});

test('Отключение лоджии возвращает обычную площадку',()=>{
 const input=inputs.loggia;
 const deck={...input.decks[0],loggia:false,projection:2.1};
 assert.equal(make({...input,decks:[deck]}).metrics.decks[1].type,'balcony');
 assert.throws(()=>make({...input,decks:[{...deck,loggia:0}]}),/оджи/);
});

test('Проверка обрамления различает второй свет и выход наличника за карниз',()=>{
 const h=build({t:6.05}),w=h.walls[2];
 const check=spec=>validateDetails(h,w,()=>true,[{spec}]);
 assert.doesNotThrow(()=>check(h.detail));
 assert.throws(()=>check({...h.detail,head:.4,side:.1,depth:.05}),/карниз/);
 assert.throws(()=>validateDetails(h,w,()=>false),/перекрыто/);
 const fixed=h.walls.map(w=>w.openings);
 const fitted=make({...source,keep:[],fixed,casing:'board',casingFit:{scope:'window'}});
 assert.equal(fitted.metrics.details[2].items[0].casing,'board');
});
