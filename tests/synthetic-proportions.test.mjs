import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly,Constraint} from '../tools/hybrid/fresh/synth/core.mjs';
import {proportions} from '../tools/hybrid/fresh/synth/proportions.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
const near=(a,b,t=1e-10)=>assert.ok(Math.abs(a-b)<t,`${a} ≠ ${b}`);
const win=(u,o={})=>({kind:'window',width:1.6,u,b:.65,t:2.55,panes:2,...o});
const entry={kind:'entry',width:1.22,u:6,b:0,t:2.42,panes:1};
const make=(rows=[],over={})=>[
 [entry,win(2.6),win(9.4)],
 [win(4,{width:1.4,b:.75,t:2.5})],
 rows.length?rows:[win(6)],
 []
];
const input=(over={})=>({
 plan:'bar',width:12,depth:8,floors:1,grade:0,roof:'flat',deck:'none',grid:'thirds',
 fixed:make(),rooms:[{id:'Зал',wall:0,floor:1,from:0,to:12,use:'living'}],
 sightlines:{floor:1,tolerance:.1,partitions:[]},
 daylight:{floor:1,points:[{id:'У окна',x:2.6,y:3,height:.8},{id:'Глубина',x:6,y:4.5,height:.85},{id:'У второго',x:9.4,y:3,height:.8}],
  outdoor:10000,transmission:.7,sky:'overcast',step:.1},
 ...over
});
const base=()=>geometryOnly(lib,input());
const source=(p,wall,index)=>p.sources.find(s=>s.wall===wall&&s.index===index).lux;

test('Площадь проёма, ratio, сдвиг и центр сохраняются; меняется только выбранное окно',()=>{
 const h=base(),before=structuredClone(h.walls),o0=h.walls[0].openings[1];
 const props=proportions(h,{wall:0,floor:1,u:2.6,ratio:1.4,shift:1.4,centerHeight:1.45});
 const h2=geometryOnly(lib,props),o=h2.walls[0].openings[1];
 assert.deepEqual(h.walls,before);
 assert.deepEqual(h2.walls.map(w=>w.openings),props.fixed);
 for(const i of [1,2,3])assert.deepEqual(h2.walls[i].openings,h.walls[i].openings);
 assert.deepEqual(h2.walls[0].openings.filter((_,i)=>i!==1),h.walls[0].openings.filter((_,i)=>i!==1));
 const area=o0.width*(o0.t-o0.b);
 near(o.width*(o.t-o.b),area,1e-12);
 near((o.t-o.b)/o.width,1.4,1e-12);
 near(o.u,o0.u+1.4);
 near((o.b+o.t)/2,1.45);
 assert.equal(o.kind,'window');
 assert.equal(o.panes,o0.panes);
 const cells=o0.panes*(lib.grids.thirds.cuts.length+1);
 const a=h.metrics.details[0].items[1],b=h2.metrics.details[0].items[1];
 assert.equal(b.cells.length,cells);
 assert.equal(a.cells.length,cells);
 near(b.glass-a.glass,-.0006298583843626915);
 sameBrief(h,h2);
});

test('Несколько ratio и умолчания shift=0, centerHeight исходный',()=>{
 const h=base(),o0=h.walls[0].openings[1],area=o0.width*(o0.t-o0.b);
 for(const [ratio,shift] of [[.5,0],[1,-.5],[1.8,.8]]){
  const props=proportions(h,{wall:0,floor:1,u:2.6,ratio,shift,centerHeight:1.49});
  const o=geometryOnly(lib,props).walls[0].openings[1];
  near(o.width,Math.sqrt(area/ratio));
  near(o.t-o.b,Math.sqrt(area*ratio));
  near(o.width*(o.t-o.b),area,1e-12);
  near(o.u,o0.u+shift);
  near((o.b+o.t)/2,1.49);
 }
 const o=geometryOnly(lib,proportions(h,{wall:0,floor:1,u:2.6,ratio:.8})).walls[0].openings[1];
 near(o.u,o0.u);
 near((o.b+o.t)/2,(o0.b+o0.t)/2);
});

test('preserve glass · аналитический корень, те же panes и grid, площадь проёма иная',()=>{
 const h=base(),o0=h.walls[0].openings[1],ratio=1.4,shift=1.4,center=1.45;
 const h2=geometryOnly(lib,proportions(h,{wall:0,floor:1,u:2.6,ratio,shift,centerHeight:center,preserve:'glass'}));
 const o=h2.walls[0].openings[1],{edge,bar}={edge:.07,bar:.05},k=lib.grids.thirds.cuts.length;
 const cw=2*edge+(o0.panes-1)*bar,ch=2*edge+k*bar,G=(o0.width-cw)*(o0.t-o0.b-ch);
 const B=ch+ratio*cw,W=(B+Math.sqrt(B*B-4*ratio*(cw*ch-G)))/(2*ratio);
 near(W,o.width);
 near(o.t-o.b,ratio*W);
 near(o.u,o0.u+shift);
 near((o.b+o.t)/2,center);
 near(h2.metrics.details[0].items[1].glass,G);
 assert.equal(o.kind,'window');
 assert.equal(o.panes,o0.panes);
 assert.equal(h2.metrics.details[0].items[1].cells.length,o0.panes*(k+1));
 assert.equal(h2.metrics.details[0].items[1].cells.length,h.metrics.details[0].items[1].cells.length);
 near(o.width*(o.t-o.b)-o0.width*(o0.t-o0.b),.0007178930740421308);
 assert.ok(o.width<o0.width&&o.t-o.b>o0.t-o0.b);
});

test('Daylight по тем же фиксированным точкам меняет только вклад выбранного окна',()=>{
 const h=base(),before=h.metrics.daylight.points;
 assert.ok(source(before[0],0,1)>0);
 const h2=geometryOnly(lib,proportions(h,{wall:0,floor:1,u:2.6,ratio:1.4,shift:1.4,centerHeight:1.45}));
 const after=h2.metrics.daylight.points,coords=ps=>ps.map(({id,x,y,height})=>({id,x,y,height}));
 assert.deepEqual(coords(after),coords(before));
 assert.deepEqual(h2.c.daylight,h.c.daylight);
 assert.ok(source(after[0],0,1)<source(before[0],0,1)*.9);
 assert.ok(after[0].lux<before[0].lux&&after[0].lux>0);
 for(const [i,p] of before.entries()){
  const other=after[i].sources.filter(s=>!(s.wall===0&&s.index===1));
  for(const s of other)near(s.lux,source(p,s.wall,s.index));
  near(after[i].lux,after[i].sources.reduce((v,s)=>v+s.lux,0),1e-9);
 }
});

test('Выбор этажа по floor и centerHeight от пола этого этажа',()=>{
 const rows=make([win(6),win(6,{b:3.85,t:5.75})]);
 const h=geometryOnly(lib,input({floors:2,fixed:rows,rooms:[
  {id:'Низ',wall:0,floor:1,from:0,to:12,use:'living'},
  {id:'Верх',wall:2,floor:2,from:0,to:12,use:'living'}]}));
 const upper=h.walls[2].openings[1],lower=h.walls[2].openings[0];
 const h2=geometryOnly(lib,proportions(h,{wall:2,floor:2,u:6,ratio:1.5,shift:.5,centerHeight:1.5}));
 assert.deepEqual(h2.walls[2].openings[0],lower);
 const o=h2.walls[2].openings[1];
 near((o.b+o.t)/2,3.2+1.5);
 near(o.u,upper.u+.5);
 near(o.width*(o.t-o.b),upper.width*(upper.t-upper.b),1e-12);
 const h3=geometryOnly(lib,proportions(h,{wall:2,floor:1,u:6,ratio:1,shift:-.5,centerHeight:1.5}));
 assert.deepEqual(h3.walls[2].openings[1],upper);
 near((h3.walls[2].openings[0].b+h3.walls[2].openings[0].t)/2,1.5);
 assert.deepEqual(h2.walls[0].openings,h.walls[0].openings);
});

test('Сгенерированный дом · fixed сохраняет остальные окна, комнаты и фактические роли',()=>{
 const h=geometryOnly(lib,{plan:'bar',width:12,depth:8,floors:1,grade:0,roof:'flat',deck:'none',seed:23,
  rooms:[{id:'Зал',wall:0,floor:1,from:0,to:12,use:'living'}]});
 const o0=h.walls[0].openings.find(o=>o.kind==='window');
 assert.ok(o0);
 const props=proportions(h,{wall:0,floor:1,u:o0.u,ratio:1.1,centerHeight:1.55});
 const h2=geometryOnly(lib,props);
 sameBrief(h,h2);
 for(const w of h.walls)for(const [i,o] of w.openings.entries())if(w.index!==0||o.u!==o0.u)
  assert.deepEqual(h2.walls[w.index].openings[i],o);
 const changed=h2.walls[0].openings.filter((o,i)=>o.u!==h.walls[0].openings[i].u||o.width!==h.walls[0].openings[i].width
  ||o.t!==h.walls[0].openings[i].t||o.b!==h.walls[0].openings[i].b);
 assert.equal(changed.length,1);
 near(changed[0].width*(changed[0].t-changed[0].b),o0.width*(o0.t-o0.b),1e-12);
 assert.ok(props.fixed.length===h.walls.length);
});

test('Отказы аргументов до геометрии',()=>{
 const h=base(),ok={wall:0,floor:1,u:2.6,ratio:1.4,shift:.2,centerHeight:1.5};
 for(const bad of [null,[],undefined])assert.throws(()=>proportions(h,bad),Constraint);
 for(const ratio of [0,-1,NaN,Infinity,'2'])assert.throws(()=>proportions(h,{...ok,ratio}),/ratio/);
 assert.throws(()=>proportions(h,{...ok,preserve:'area'}),/preserve/);
 assert.throws(()=>proportions(h,{...ok,extra:1}),/Неизвестный/);
 for(const wall of [-1,4,1.5,'0'])assert.throws(()=>proportions(h,{...ok,wall}),Constraint);
 for(const floor of [0,2,1.5])assert.throws(()=>proportions(h,{...ok,floor}),Constraint);
 for(const shift of [NaN,Infinity,'0'])assert.throws(()=>proportions(h,{...ok,shift}),/shift/);
 for(const centerHeight of [NaN,Infinity,'1'])assert.throws(()=>proportions(h,{...ok,centerHeight}),/centerHeight/);
 assert.throws(()=>proportions(h,{...ok,u:NaN}),Constraint);
 assert.throws(()=>proportions(h,{...ok,u:6}),/окно/);
 assert.throws(()=>proportions(h,{...ok,wall:2,floor:2}),/этажа/);
});

test('Геометрические конфликты отклоняет штатный geometryOnly, без обхода',()=>{
 const h=base(),p=over=>proportions(h,{wall:0,floor:1,u:2.6,ratio:1.4,shift:.2,centerHeight:1.45,...over});
 for(const bad of [{shift:-2.6},{shift:1.8},{centerHeight:.5},{centerHeight:2.4}])
  assert.throws(()=>geometryOnly(lib,p(bad)),Constraint);
 const rooms=[{id:'Лев',wall:0,floor:1,from:0,to:4,use:'living'},{id:'Прав',wall:0,floor:1,from:4,to:12,use:'kitchen'}];
 const hb=geometryOnly(lib,input({rooms}));
 assert.throws(()=>geometryOnly(lib,proportions(hb,{wall:0,floor:1,u:2.6,ratio:1.4,shift:1,centerHeight:1.45})),Constraint);
 assert.throws(()=>geometryOnly(lib,proportions(h,{wall:0,floor:1,u:2.6,ratio:50,preserve:'glass',centerHeight:1.5})),Constraint);
});

test('Подбор крыши или навеса не отключается без явного решения',()=>{
 for(const patch of [{roofView:{azimuth:0,elevation:0,target:0}},
  {lightGoal:{ratios:[.5,1],minimum:{Кухня:1,Центр:1,Гостиная:1}},canopy:true}]){
  const h=geometryOnly(lib,{...lib.lightExample,...patch});
  assert.throws(()=>proportions(h,{wall:0,floor:1,u:3,ratio:1}),/подбор/);
 }
});

function sameBrief(h,h2){
 assert.deepEqual(h2.c.rooms,h.c.rooms);
 assert.deepEqual(h2.brief.roles,h.brief.roles);
 assert.deepEqual(h2.c.roles,h.brief.roles);
}
