import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly,roofAt} from '../tools/hybrid/fresh/synth/core.mjs';
import {projectRoof} from '../tools/hybrid/fresh/synth/roofview.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const make=c=>geometryOnly(lib,{plan:'bar',width:12,depth:8,deck:'none',grade:0,...c});
const near=(x,y,tol=1e-6)=>assert.ok(Math.abs(x-y)<tol,x+' ≠ '+y);
const view=(h,azimuth=0,elevation=0)=>projectRoof(h,{azimuth,elevation});
test('36 · фронтон принадлежит стене, вид сбоку показывает один скат',()=>{
 const h=make({});
 near(view(h).roof,0);
 near(view(h).body,12*(6.4+1));
 near(view(h,90).roof,16);
 near(view(h,90).body,8*6.4);
 near(view(h,270).share,2/8.4);
});
test('36 · ортогональная площадь плоской крыши и двух стен',()=>{
 const h=make({roof:'flat'});
 for(const a of [0,30,45,90,120,180,270]){
  const r=view(h,a,30),rad=a*Math.PI/180;
  near(r.roof,48);
  near(r.body,(12*Math.abs(Math.cos(rad))+8*Math.abs(Math.sin(rad)))*6.4*Math.cos(Math.PI/6));
 }
 near(view(h).share,0);near(view(h,45,90).share,1);
});
test('36 · за ближней стеной не видны дальняя стена и нижнее крыло',()=>{
 const h=make({wings:[{wall:2,from:1,to:8,depth:4,floors:1,roof:'flat',rise:0}]});
 near(view(h).blocks[1].body,0);
 near(view(h,180).blocks[1].body,7*3.2);
 near(view(h,180).body,view(h).body);
 near(view(make({plan:'court'}),180).body,12*7.4);
});
test('57 · излом и разные уклоны различимы, подъём и конёк сохранены',()=>{
 const c={ridgeAt:.4,breakRun:.25},h=make({...c,fold:.5}),r=h.metrics.roofSection;
 assert.equal(r.sides.length,2);
 for(const side of r.sides)assert.ok(side.lower>side.upper);
 near(r.eavesDelta,0);
 assert.ok(r.asymmetric);
 near(roofAt(h.planes,4.8,0),8.4);
 near(roofAt(h.planes,1.2,0),7.65);
 near(view(h).body,12*(6.4+1.375));
 assert.equal(h.walls[0].top.length,5);
 near(h.composition.walls[0].gable.u,4.8);
 assert.equal(make(c).metrics.roofSection.folded,false);
 assert.equal(make({fold:.5}).metrics.roofSection.asymmetric,false);
});
test('Недопустимый ракурс, форма и шаг отклоняются',()=>{
 for(const camera of [{elevation:-1},{azimuth:'3'},{step:0},{step:5},{azimuth:0,elevation:0,extra:1},false,{}])
  assert.throws(()=>make({roofView:camera}),/Проекция/);
 for(const c of [{fold:1},{breakRun:0},{roof:'hip',fold:.2}])assert.throws(()=>make(c));
});
test('Кровля крыла между стенами, смена направления и независимость от земли',()=>{
 const wings=[{wall:2,from:1,to:8,depth:4,floors:1,roof:'flat',rise:0}];
 const h=make({roof:'flat',wings}),layers=[];
 const r=projectRoof(h,{azimuth:180,elevation:20},(id,key,x,width)=>{
  if(x<=-8.001&&x+width>-8.001)layers.push(id+key);
 });
 assert.deepEqual(layers,['1body','1roof','0body','0roof']);
 near(r.roof,124*Math.sin(Math.PI/9));
 near(view(h,0,20).blocks[1].roof,0);
 assert.deepEqual(view(h,35,20),view(make({roof:'flat',wings,grade:16,base:1.5}),35,20));
});
test('Тыльный скат исчезает, когда уклон круче луча',()=>{
 for(const rise of [1.5,8*Math.tan(Math.PI/9),3.5]){
  const h=make({roof:'shed',rise});
  near(view(h,180).roof,0);
  near(view(h,180,20).roof,12*Math.max(0,8*Math.sin(Math.PI/9)-rise*Math.cos(Math.PI/9)));
 }
});
test('Подбор подъёма с сохранением осей, при невидимой крыше сохраняется исходный',()=>{
 const h=make({}),fixed=h.walls.map(w=>w.openings);
 const fit=azimuth=>make({fixed,rise:1.75,roofView:{azimuth,elevation:0,target:1/3}});
 const a=fit(90),b=fit(0);
 near(a.c.rise,3.2);
 near(a.metrics.roofView.search.error,0);
 assert.deepEqual(a.walls.map(w=>w.openings),fixed);
 near(b.c.rise,1.75);
 assert.equal(b.metrics.roofView.search.constant,true);
 assert.equal(make({roof:'flat',roofView:{azimuth:0,elevation:20,target:0}}).metrics.roofView.search.constant,true);
 for(const target of [-1,1.1,null])assert.throws(()=>make({roofView:{azimuth:0,elevation:0,target}}));
});
