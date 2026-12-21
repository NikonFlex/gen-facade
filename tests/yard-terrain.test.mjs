import test from 'node:test';
import assert from 'node:assert/strict';
import {layout,plots,styles,validate} from '../tools/hybrid/fresh/synth/yard.mjs';
import {earthworks,level,terrainProfile,stairway,splitRing} from '../tools/hybrid/fresh/synth/yardTerrain.mjs';
import {inside} from '../tools/hybrid/fresh/synth/yardGeometry.mjs';
import {sizeOf} from '../tools/hybrid/fresh/synth/yardGarden.mjs';
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-7,a+' != '+b);
const area=r=>Math.abs(r.reduce((a,[x,z],i)=>{const [u,v]=r[(i+1)%r.length];return a+x*v-z*u},0))/2;
test('Выемка и насыпь: три треугольника на прямоугольнике шириной 10 м',()=>{
 const ring=[[0,9],[10,9],[10,-18],[0,-18]];
 for(const sign of [1,-1]){
  const {cut,fill}=earthworks(ring,sign);
  near(cut,sign>0?1.22:30.42);
  near(fill,sign>0?30.42:1.22);
 }
});
test('Оба склона, десять участков, семь профилей, лестница в проёме стены',()=>{
 for(const plot of plots)for(const style of styles)for(const sign of [1,-1]){
  const plan=layout(plot,style,{mode:'terrain',sign});
  const {ring,zones,beds,route,items}=plan;
  validate(plan);
  const {wall,rise,tread,count}=terrainProfile;
  const stairs=stairway(route,sign);
  assert.equal(count,6);
  near(rise*count,.9);
  near(level(0,sign),0);
  near(level(-8,sign),0);
  near(level(-12,sign,true),sign*.4);
  near(level(zones.retreat[3],sign),sign*.9);
  assert.ok(inside(ring,stairs.box));
  assert.equal(stairs.steps.length,count-1);
  let h=0;
  for(const step of stairs.steps){
   near(step.height-h,sign*rise);
   near(step.end-step.start,tread);
   h=step.height;
  }
  near(sign*.9-h,sign*rise);
  assert.ok(stairs.box[1]<=wall&&stairs.box[3]>=wall);
  const parts=splitRing(ring,wall);
  near(area(parts[0])+area(parts[1]),area(ring));
  const {cut,fill}=earthworks(ring,sign);
  assert.ok(cut>=0&&fill>=0&&cut+fill>0);
  for(const [,z,,v] of [...Object.values(zones),...beds])assert.equal(level(z,sign),level(v,sign));
  for(const t of items){
   const d=sizeOf(t.id,t.s)[1];
   assert.ok(Math.abs(t.z-wall)>d/2+.1);
  }
 }
});
test('Наклонный переход через стену и отсутствующая лестница отклоняются',()=>{
 assert.throws(()=>stairway([[1,0],[2,-13]],1),/лестниц/i);
 assert.throws(()=>stairway([[1,0],[1,-6]],1),/лестниц/i);
});

import {surface,pathTriangles} from '../tools/hybrid/fresh/synth/yardGrading.mjs';

test('Две половины мощения стыкуются со ступенями и не перекрывают марш',()=>{
 for(const sign of [-1,1]){
  const {route}=layout(plots[2],styles[1],{mode:'terrain',sign});
  const stairs=stairway(route,sign);
  const triangles=pathTriangles(route,sign,0,stairs);
  for(const [x,y,z] of triangles.flat()){
   assert.ok(z<=stairs.box[1]||z>=stairs.box[3]);
   near(y,.012+(z<=stairs.box[1]?sign*.9:0));
  }
  for(const z of [stairs.box[1],stairs.box[3]]){
   const ends=triangles.flat().filter(p=>p[2]===z).map(p=>p[0]);
   near(Math.min(...ends),stairs.box[0]);near(Math.max(...ends),stairs.box[2]);
  }
 }
});
test('Three.js — суммарная площадь проекции верхних граней совпадает с контуром',
 {skip:!process.env.YARD_THREE},async()=>{
 const T=await import(process.env.YARD_THREE);
 for(const {ring,name} of plots)for(const raw of [true,false])for(const sign of [-1,1]){
  const root=new T.Group();
  surface(T,root,0,ring,styles[0],sign,raw);
  let sum=0;
  for(const mesh of root.children){
   const g=mesh.geometry,p=g.getAttribute('position');
   for(let i=0;i<g.groups[0].count;i+=3){
    const triangle=[i,i+1,i+2].map(j=>[p.getX(j),-p.getY(j)]);
    if(p.getZ(i)<Math.min(0,...ring.map(q=>level(q[1],sign,raw)))-.2)continue;
    sum+=area(triangle);
   }
  }
  assert.ok(Math.abs(sum-area(ring))<.001,name+' '+raw+' '+sum);
 }
});

test('Независимая сверка объёмов с послойным суммированием на всех десяти контурах',()=>{
 for(const {ring} of plots){
  const limit=-Math.min(...ring.map(p=>p[1]));
  const step=.002;
  let cut=0,fill=0;
  for(let n=0;n<(limit-8)/step;n++){
   const depth=8+(n+.5)*step;
   const xs=[];
   for(let j=0;j<ring.length;j++){
    const [x,z]=ring[j],[u,v]=ring[(j+1)%ring.length];
    if((z>-depth)!==(v>-depth))xs.push(x+(u-x)*(-depth-z)/(v-z));
   }
   assert.equal(xs.length,2);
   const change=(depth>9.2 ? .9 : 0)-(depth-8)*.1;
   const volume=change*Math.abs(xs[0]-xs[1])*step;
   cut+=Math.max(0,-volume);fill+=Math.max(0,volume);
  }
  const exact=earthworks(ring,1);
  assert.ok(Math.abs(cut-exact.cut)<.0001&&Math.abs(fill-exact.fill)<.0001);
 }
});
