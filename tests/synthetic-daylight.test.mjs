import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
const window={kind:'window',width:1.6,u:6,b:.65,t:2.55,panes:1};
const entry={kind:'entry',width:1.22,u:6,b:0,t:2.42,panes:1};
const fixed=[[entry],[],[window],[]];
const sightlines={floor:1,tolerance:.1,partitions:[]};
const input={plan:'bar',floors:1,deck:'none',grade:0,roof:'flat',fixed,sightlines};
const points=[{id:'центр',x:6,y:4,height:.8}];
const daylight={floor:1,points,transmission:.7,outdoor:10000,step:.1};
const measure=(options={},c={})=>geometryOnly(lib,{...input,...c,daylight:{...daylight,...options}}).metrics.daylight;
test('Одно окно · равномерное небо и точная формула для прямоугольника',()=>{
 const r=measure({sky:'uniform',step:.04}).points[0];
 const d=4+.07,half=.73,top=2.55-.07-.8;
 const f=z=>Math.atan(half/Math.hypot(d,z))/Math.hypot(d,z);
 const lux=7000*d*(f(0)-f(top))/Math.PI;
 assert.ok(Math.abs(r.lux-lux)<.02,JSON.stringify({r,lux}));
 assert.equal(r.exitLux,0);
 assert.equal(r.lux,r.windowLux);
});
test('Линейность и границы расчёта',()=>{
 const a=measure().points[0].lux;
 assert.ok(a>0);
 assert.equal(measure({outdoor:5000}).points[0].lux,a/2);
 assert.equal(measure({transmission:0}).points[0].lux,0);
 assert.equal(measure({points:[{...points[0],height:2.6}]}).points[0].lux,0);
 const partitions=[{a:[0,6],b:[12,6],doors:[]}];
 assert.equal(measure({},{sightlines:{...sightlines,partitions}}).points[0].lux,0);
});
test('План этажа и расчётные точки обязательны',()=>{
 for(const bad of [{points:[]},{points:[...points,...points]},{step:0},{transmission:2},{sky:'unknown'},{outdoor:-20},
  {points:[{...points[0],y:8}]},{points:[{...points[0],x:20}]},{extra:true}]){
  assert.throws(()=>measure(bad),/Небо/);
 }
 for(const s of [null,{...sightlines,partitions:null}])assert.throws(()=>measure({},{sightlines:s}),/Небо/);
});
test('Пасмурное и равномерное небо нормированы на одну горизонтальную освещённость',async()=>{
 const {radiance}=await import('../tools/hybrid/fresh/synth/daylight.mjs');
 for(const sky of ['overcast','uniform']){
  let value=0;
  for(let i=0;i<1000;i++){
   const sin=(i+.5)/1000;
   value+=radiance(sky,sin)*2*Math.PI*sin/1000;
  }
  assert.ok(Math.abs(value-1)<1e-6);
 }
 assert.ok(Math.abs(radiance('overcast',1)/radiance('overcast',0)-3)<1e-12);
});
test('Верхний этаж, проём в перегородке и разные высоты пересечения',()=>{
 const full=measure().minimum;
 const above={...window,b:window.b+3.2,t:window.t+3.2};
 const upstairs=measure({floor:2},{floors:2,sightlines:{...sightlines,floor:2},fixed:[[entry],[],[window,above],[]]});
 assert.ok(Math.abs(full-upstairs.minimum)<1e-8);
 const doors=top=>[{from:4,to:8,bottom:0,top}];
 const through=top=>measure({},{sightlines:{...sightlines,partitions:[{a:[0,6],b:[12,6],doors:doors(top)}]}}).minimum;
 assert.equal(through(.7),0);
 assert.ok(through(1.2)>0&&through(1.2)<full);
 assert.equal(through(1.8),full);
});
test('Навес отсекает небо, стеклянный выход измеряется отдельно',()=>{
 const a=lib.lightExample;
 const open=geometryOnly(lib,a),covered=geometryOnly(lib,{...a,canopy:true});
 assert.deepEqual(open.walls,covered.walls);
 assert.ok(covered.metrics.daylight.points[0].lux<open.metrics.daylight.points[0].lux);
 const exit={...window,kind:'exit',b:0,t:2.42,width:1.22};
 const r=measure({},{fixed:[[entry],[],[exit],[]],decks:[{wall:2,floor:1,u:6,span:3,projection:1.8,cover:false}]}).points[0];
 assert.ok(r.exitLux>0&&r.exitLux===r.lux&&r.windowLux===0);
});
test('Подбор навеса · максимум из списка с допуском в каждой точке на двух шагах',()=>{
 const c=lib.lightExample;
 const run=values=>geometryOnly(lib,{...c,canopy:true,lightGoal:{ratios:[.3,1,.6],
  minimum:Object.fromEntries(values.map((v,i)=>[c.daylight.points[i].id,v]))}});
 const h=run([125,10,20]);
 assert.deepEqual(h.walls.map(w=>w.openings),c.fixed);
 const {candidates}=h.metrics.daylight.search;
 assert.equal(candidates.length,3);
 assert.equal(h.c.coverRatio,Math.max(...candidates.filter(v=>v.passed).map(v=>v.ratio)));
 assert.ok(h.c.coverRatio<1);
 assert.ok(candidates.find(v=>v.ratio===1).shortfall>0);
 assert.throws(()=>run([0,200,0]),/нет вылета/);
 assert.throws(()=>run([10]),/по каждой точке/);
 assert.throws(()=>run([10,-1,2]),/по каждой точке/);
 assert.throws(()=>geometryOnly(lib,{...c,lightGoal:{ratios:[.6],minimum:{}}}),/нет навесов/);
});
