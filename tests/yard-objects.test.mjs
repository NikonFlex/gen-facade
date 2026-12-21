import {styles} from '../tools/hybrid/fresh/synth/yardGarden.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';
import {renderCar,renderRetreat} from '../tools/hybrid/fresh/synth/yardObjects.mjs';

const vector=()=>({set(x,y,z){Object.assign(this,{x,y,z})}});
class Mesh{
 constructor(geometry){
  this.geometry=geometry;
  this.position=vector();
  this.scale=vector();
 }
}
class Group{
 children=[];
 add(mesh){this.children.push(mesh)}
}
const T=process.env.YARD_THREE?await import(process.env.YARD_THREE):{
 Group,Mesh,BoxGeometry:class Box{},SphereGeometry:class Sphere{},MeshStandardMaterial:class{},
};
function measure(group,width,depth){
 assert.ok(group.children.length>0);
 const parts=group.children.map(({geometry,position:p,scale:s})=>{
  assert.ok(Math.abs(p.x)+s.x/2<=width);
  assert.ok(Math.abs(p.z)+s.z/2<=depth);
  assert.ok(p.y>=s.y/2-1e-8);
  return [geometry.constructor.name,p.x,p.y,p.z,s.x,s.y,s.z];
 });
 if(T.Box3){
  const {min,max}=new T.Box3().setFromObject(group);
  assert.ok(min.y>=-1e-6&&min.x>=-width&&max.x<=width&&min.z>=-depth&&max.z<=depth);
 }
 return JSON.stringify(parts);
}

test('Семь геометрически разных композиций вписываются на площадку',()=>{
 const shapes=new Set();
 for(const style of styles){
  const group=new T.Group();
  renderRetreat(T,group,style);
  shapes.add(measure(group,2.9,1.9));
 }
 assert.equal(shapes.size,7);
});
test('Машина помещается на парковке',()=>{
 const group=new T.Group();
 renderCar(T,group);
 measure(group,1.4,2.5);
});
