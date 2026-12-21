import {roofFaces} from '../tools/hybrid/fresh/synth/roofForms.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly,roofAt,roofTriangles,sheet,elevation21,Constraint} from '../tools/hybrid/fresh/synth/core.mjs';
import {blockHit} from '../tools/hybrid/fresh/synth/shade.mjs';
import {projectRoof} from '../tools/hybrid/fresh/synth/roofview.mjs';
const T={Vector2:class{constructor(x,y){this.x=x;this.y=y}},
 ShapeUtils:{triangulateShape:p=>{assert.equal(p.length,4);return [[0,1,2],[0,2,3]]}}};
const input={plan:'bar',roof:'gable',grade:0,depth:8,width:12,deck:'none',rise:3,ridgeAt:.4};
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-7,a+' != '+b);
const build=c=>geometryOnly(lib,{...input,...c});
function area([a,b,c]){
 return ((b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1]))/2;
}
function mesh(h){
 const tris=roofTriangles(h,T);
 let total=0;
 for(const t of tris){
  const A=area(t.map(([x,,z])=>[x,-z]));
  assert(A>0);total+=A;
  const [x,y,z]=[0,1,2].map(i=>t.reduce((s,p)=>s+p[i],0)/3);
  close(y,roofAt(h,x,-z));
 }
 close(total,h.c.width*h.c.depth);
}
test('Два конька, четыре ендовы и восемь граней покрывают план один раз',()=>{
 const h=build({gableForm:'cross'}),H=h.eaves,R=h.c.rise;
 assert.equal(roofTriangles(h,T).length,8);
 mesh(h);
 for(const [a,b] of h.pts){
  const x=(a+4.8)/2,z=(b+4)/2,t=roofAt(h,x,z);
  close(t,H+R/2);
  assert(roofAt(h,x+(a?-.1:.1),z+(b?.1:-.1))>t);
  assert(roofAt(h,x+(a?.1:-.1),z+(b?-.1:.1))>t);
 }
 for(const w of h.walls){
  assert.equal(w.top.length,3);
  close(w.top[1][1],H+R);
 }
});
test('Кровля полувальмы совпадает с 123 и имеет верхние торцевые скаты',()=>{
 const h=build({gableForm:'half'}),plain=build({decor:{required:[123]}});
 assert.deepEqual(h.planes,plain.planes);
 assert.deepEqual(h.walls.map(w=>w.top),plain.walls.map(w=>w.top));
 close(h.walls[0].top[1][1],h.eaves+1.65);
 mesh(h);
});
test('Профили стен и проекции из JSON совпадают с высотами треугольников',()=>{
 for(const gableForm of ['half','cross']){
  const h=JSON.parse(JSON.stringify(build({gableForm})));
  for(const w of h.walls)for(const [u,y] of w.top){
   const [x,z]=w.start.map((a,i)=>a+(w.end[i]-a)*u/w.length);
   close(y,roofAt(h,x,z));
  }
  for(const azimuth of [0,90]){
   const r=projectRoof(h,{azimuth,elevation:0,step:.01});
   const span=azimuth?h.c.depth:h.c.width;
   const averageRise=gableForm==='cross'?1:azimuth?1-.18*.45:.5;
   close(r.roof+r.body,span*(h.eaves+h.c.rise*averageRise));
   const w=h.walls[azimuth?1:0];
   const wall=w.top.slice(1).reduce((a,[x,y],i)=>a+(x-w.top[i][0])*(y+w.top[i][1])/2,0);
   close(r.body,wall);
   const slopes=roofFaces(h,w).reduce((sum,p)=>sum+Math.abs(p.reduce((a,[x,y],i)=>{
    const [u,v]=p[(i+1)%p.length];
    return a+x*v-y*u;
   },0))/2,0);
   close(r.roof,slopes);
  }
 }
});
test('SVG включает видимую кровлю и высшую точку, не меняет старое оформление',()=>{
 for(const gableForm of ['half','cross']){
  const h=build({gableForm});
  h.colors={main:'#eee',trim:'#aaa',roof:'#333',plinth:'#999',glass:'#666'};
  h.material={svg:''};
  assert(sheet(h).includes('data-form='));
  for(const w of h.walls){
   const svg=elevation21(h,w);
   assert(svg.includes('data-form="'+gableForm+'"'));
   assert(+svg.match(/viewBox="[^ ]+ ([^ ]+)/)[1]<=-h.eaves-h.c.rise);
  }
  assert(!sheet({...h,roofForm:null}).includes('data-form='));
 }
});
test('Тень обоих щипцов над низким карнизом',()=>{
 const h=build({gableForm:'cross'}),y=h.eaves+2;
 assert(blockHit(h,[.1,y,1],[0,0,-1]));
 assert(!blockHit(h,[.1,y,1],[0,0,-1],1.3));
 assert(!blockHit(h,[.1,y+2,1],[0,0,-1]));
});
test('Нижнее крыло остаётся в меше, fixed и keep не сдвигаются',()=>{
 const wings=[{wall:1,from:1,to:7,depth:4,floors:1,roof:'gable',rise:1.55}];
 const h=build({wings}),fixed=h.walls.map(w=>w.openings);
 for(const gableForm of ['cross','half']){
  const a=build({wings,gableForm,fixed});
  assert.deepEqual(a.walls.map(w=>w.openings),fixed);
  assert(roofTriangles(a,T).some(t=>t.some(([x])=>x>12)));
  const k=build({wings,gableForm,keep:[{wall:0,openings:fixed[0]}]});
  assert.deepEqual(k.walls[0].openings,fixed[0]);
 }
});
test('Несовместимые планы, изломы и отверстия не дают неверное покрытие',()=>{
 for(const gableForm of ['cross','half'])for(const c of [
  {plan:'cut'},{fold:.2},{roof:'hip'},{decor:{items:[125]}},{decor:{required:[132]}},
  {ridgeLock:{}},{roofView:{azimuth:0,elevation:30}},{decor:{items:[122]}}
 ])assert.throws(()=>build({gableForm,...c}),Constraint);
 assert.throws(()=>build({gableForm:'cross',decor:{required:[123]}}),Constraint);
 assert.throws(()=>build({gableForm:'wrong'}),Constraint);
});
