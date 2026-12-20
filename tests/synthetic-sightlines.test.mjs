import {test} from 'node:test';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
const win=(u,b=.65,t=2.55)=>({u,b,t,width:1.2,kind:'window',panes:2});
const part=(x,doors=[])=>({a:[x,0],b:[x,8],doors});
const door={from:1,to:3,bottom:0,top:2.1};
const settings={floor:1,tolerance:.01,partitions:[]};
function house(s={},c={},left=6){
 const keep=[{wall:1,openings:[win(2)]},{wall:3,openings:[win(left)]}];
 return geometryOnly(lib,{width:12,depth:8,plan:'bar',deck:'none',keep,sightlines:{...settings,...s},...c});
}
const pair=(...args)=>house(...args).metrics.sightlines.pairs.find(p=>p.walls[0]===1&&p.walls[1]===3);
test('Перпендикулярная ось, сдвиг, неизвестный план, глухая перегородка и косяк',()=>{
 assert.equal(pair().status,'clear');
 assert.equal(pair({},{},6.02).status,'offset');
 assert.equal(pair({},{},5.995).status,'clear');
 assert.equal(pair({partitions:null}).status,'unknown');
 assert.equal(pair({partitions:[part(5)]}).status,'wall');
 assert.equal(pair({partitions:[part(5,[{...door,from:2}])]}).status,'wall');
 assert.equal(pair({partitions:[{a:[2,2],b:[8,2],doors:[]}]}).status,'wall');
});
test('Общая высота обоих окон и всех внутренних проёмов',()=>{
 const div=(x,d)=>({a:[x,.5],b:[x,7.5],doors:[d]});
 const a=div(3,door),b=div(8,{...door,bottom:1.5,top:2.8});
 assert.deepEqual(pair({partitions:[a,b]}).interval,[1.5,2.1]);
 b.doors[0].bottom=2.1;
 const r=pair({partitions:[a,b]});
 assert.equal(r.status,'height');
 assert.equal(r.planClear,true);
});
test('Во дворе ось выходит за контур этажа, даже когда проёмы совпадают',()=>{
 const keep=[{wall:1,openings:[win(6)]},{wall:7,openings:[win(2)]}];
 const h=house({},{plan:'court',keep});
 assert.equal(h.metrics.sightlines.pairs.find(p=>p.walls.join()==='1,7').status,'outside');
 assert.throws(()=>house({partitions:[{a:[1,6],b:[11,6],doors:[]}]},{plan:'court',keep}),/контур/);
});
test('В крыло ведёт только явно заданный проём на стыке',()=>{
 const wings=[{wall:1,from:1,to:7,depth:3,floors:1,roof:'flat',rise:0}];
 const keep=[{wall:3,openings:[win(4)]},{wall:5,openings:[win(3)]}];
 const read=joins=>house({joins},{wings,keep}).metrics.sightlines.pairs.find(p=>p.walls.join()==='3,5');
 assert.equal(read([]).status,'joint');
 assert.equal(read([{wall:1,doors:[{...door,from:2,to:4}]}]).status,'clear');
});
test('Отказ для некорректной геометрии, режима и нулевого знаменателя',()=>{
 for(const bad of [{floor:4},{tolerance:-1},{partitions:[part(13)]},{partitions:[part(3,[door,door])]},
  {partitions:[part(2,[{...door,top:4}])]},{joins:[{wall:1,doors:[]}]},{goal:'clear',partitions:null},
  {partitions:[{a:[1,1],b:[1,1],doors:[]}]},{goal:'x'},{wrong:true}])assert.throws(()=>house(bad),/Оси/);
 const h=house({},{keep:[1,2,3].map(wall=>({wall,openings:[]}))});
 assert.equal(h.metrics.sightlines.clearShare,null);
});
test('Подбор по числу сквозных осей и сохранение fixed',()=>{
 for(const goal of ['clear','avoid']){
  const h=house({goal},{seed:0,keep:[]});
  const scores=h.choice.candidates.filter(c=>!c.rejection&&(c.axisBase||c.axisMove)).map(c=>c.through);
  assert.ok(new Set(scores).size>1);
  assert.equal(h.metrics.sightlines.clear,(goal==='clear'?Math.max:Math.min)(...scores));
  const fixed=h.walls.map(w=>w.openings);
  assert.deepEqual(house({goal:'avoid'},{seed:0,keep:[],fixed}).walls,h.walls);
 }
});
test('Внешняя ось и неперекрывающиеся стены исключены из долей',()=>{
 const keep=[{wall:1,openings:[win(6)]},{wall:7,openings:[win(2)]}];
 const r=house({},{plan:'court',keep}).metrics.sightlines;
 assert.ok(r.outside>0);
 assert.equal(r.aligned,r.pairs.filter(p=>p.a&&p.status!=='outside').length);
 const wings=[{wall:1,from:1,to:7,depth:3,floors:1,roof:'flat',rise:0}];
 const w=house({},{wings,keep:[]}).metrics.sightlines;
 assert.ok(!w.pairs.some(p=>['0,6','2,4'].includes(p.walls.join())));
});
test('Проверки до подбора и явный отказ для legacy',()=>{
 assert.throws(()=>house({partitions:[part(20)]},{keep:[]}),/^Error: Оси/);
 assert.throws(()=>house({goal:'clear'},{composition:'legacy',keep:[]}),/Оси/);
});
test('Противоположное окно привязывается к заданной оси без сдвига keep',()=>{
 const kept=[win(3.2)],keep=[{wall:1,openings:kept}];
 const h=house({goal:'clear'},{seed:0,keep,roles:['street','side','garden','side']});
 assert.deepEqual(h.walls[1].openings,kept);
 assert.ok(h.metrics.sightlines.pairs.some(r=>r.walls.join()==='1,3'&&r.status==='clear'));
});
test('Подбор осей не добавляет окна ради выигрыша',()=>{
 const c={seed:0,keep:[]};
 const counts=h=>h.walls.map(w=>[0,1].map(f=>w.openings.filter(o=>o.kind==='window'&&Math.floor(o.b/h.c.level)===f).length));
 const before=counts(house({},c));
 for(const goal of ['clear','avoid'])assert.deepEqual(counts(house({goal},c)),before);
});
test('Торец перегородки не может быть посередине входной двери',()=>{
 assert.throws(()=>house({partitions:[part(6)]}),/торец/);
});
