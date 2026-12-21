import {test,assert,lib} from './gf21-fixtures.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {check31} from '../tools/hybrid/fresh/synth/check31.mjs';

const catalog={...lib,materials:{slats:{}},themes:[{colors:{
 main:'#eeeeee',trim:'#221122',accent:'#994422',plinth:'#443333',roof:'#333333'}}]};
const house=(options={})=>generate(catalog,{theme:0,grade:0,plan:'bar',deck:'none',...options});
const freeze=h=>structuredClone(h.walls.map(w=>w.openings));

test('3.1 · смена оформления не меняет объём, смена плана или скатов меняет',()=>{
 const base=house(),a=check31(base);
 assert.equal(a.signature,check31(house({colors:{main:'#ffaaff'},decor:{items:[116]}})).signature);
 assert.notEqual(a.signature,check31(house({width:13})).signature);
 assert.notEqual(a.signature,check31(house({roof:'flat',fixed:freeze(base)}),base).signature);
 assert.equal(a.openings,base.walls.flatMap(w=>w.openings).length);
 assert.equal(a.windows,a.openings-1);
});

test('3.1 · геометрически допустимая подмена окна на миллиметр исключает дом',()=>{
 const base=house(),fixed=freeze(base);
 fixed.flat().find(o=>o.kind==='window').u+=.001;
 const altered=house({fixed});
 assert.throws(()=>check31(altered,base),/проём/);
 assert.throws(()=>check31(house({width:13}),base),/контур/);
});

test('3.1 · совпадения номинальных проёмов недостаточно при потере панорамного выреза',()=>{
 const opts={profile:'wide',decor:{items:[30]}},base=house(opts);
 const candidate=house({...opts,fixed:freeze(base)});
 assert.ok(base.decor.parts.some(p=>p.cut));
 assert.deepEqual(freeze(base),freeze(candidate));
 assert.throws(()=>check31(candidate,base),/вырез/);
});

test('3.1 · выпуски учитывают стык, пропуск детали на отдельной стене допустим',()=>{
 const h=house({decor:{items:[116,117,118,119,127]}});
 const a=check31(h);
 assert.deepEqual(a.applied,[116,117,118,119]);
 assert.deepEqual(a.skipped,[127]);
 assert.equal(a.outlets,2);
 for(const p of h.decor.parts.filter(p=>p.id===118))for(const point of p.points)point[0]+=.001;
 assert.equal(check31(h).outlets,0);
 h.c.decor.required=[127];
 assert.throws(()=>check31(h),/обязательная деталь/);
});

test('3.1 · при отсутствии входа или окон отбор отказывает',()=>{
 for(const kind of ['entry','window']){
  const h=house();
  for(const w of h.walls)w.openings=w.openings.filter(o=>o.kind!==kind);
  assert.throws(()=>check31(h),kind==='window'?/окон/:/вход/);
 }
});

test('3.1 · повреждение геометрии или чисел в листе ведёт к отказу',()=>{
 const h=house();
 h.platforms[0].center[2]=Infinity;
 assert.throws(()=>check31(h),/геометри/);
 const broken=house();
 broken.metrics.details[0].items[0].parts[0].x=NaN;
 assert.throws(()=>check31(broken),/SVG|геометри/);
});

test('3.1 · смещённая стойка или разрыв примыкания исключают дом',()=>{
 const h=house({depth:9,wings:[{wall:1,from:1,to:7,depth:3,floors:1,roof:'shed',rise:1}],
  decks:[{wall:2,u:6,span:5,projection:2,floor:1,cover:true}]});
 const broken=structuredClone(h);
 broken.walls[1].join.top[0][1]+=.001;
 assert.throws(()=>check31(broken),/примыкание/);
 h.platforms.find(p=>p.part==='support').center[0]+=10;
 assert.throws(()=>check31(h),/стойки/);
 assert.doesNotThrow(()=>check31(house({decks:[{wall:2,u:6,span:5,projection:2,floor:2}]})));
});

test('3.1 · при потере атрибута цвета в листе SVG выдаётся отказ',()=>{
 const h=house();
 delete h.colors.door;
 assert.throws(()=>check31(h),/SVG/);
});
