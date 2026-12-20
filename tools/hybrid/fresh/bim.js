import * as T from './three.module.js';

// Крупные элементы из IFC. Отдельная группа для освобождения ресурсов при смене вида.
export function addBim(group,parts,spread){
 const shell=new T.Group();
 const colors={outside:0xf5ebd6,inside:0xbbb5a8,roof:0x506969,floor:0xe6e1d7};
 for(const m of parts){
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(m.points.flat(),3));
  g.setIndex(m.faces);
  const shape=g.toNonIndexed();
  g.dispose();shape.computeVertexNormals();
  const panel=new T.Mesh(shape,new T.MeshLambertMaterial({color:colors[m.kind],side:T.DoubleSide,polygonOffset:m.kind==='roof',polygonOffsetFactor:-2,polygonOffsetUnits:-2}));
  panel.add(new T.LineSegments(new T.EdgesGeometry(shape,25),new T.LineBasicMaterial({color:0x647470})));
  panel.position.z=spread*m.level+(m.kind==='roof' && m.points.length===4 ? .002 : 0);
  shell.add(panel);
 }
 group.add(shell);return shell;
}
export function roomLabels(rooms,cam){
 const node=document.getElementById('names');
 node.replaceChildren();
 for(const r of rooms){
  const points=r.footprint.coordinates[0];
  const mid=i=>(Math.min(...points.map(p=>p[i]))+Math.max(...points.map(p=>p[i])))/2;
  const screen=new T.Vector3(mid(0),mid(1),0).project(cam);
  const label=document.createElement('span');
  label.textContent=r.name;
  label.style.left=(1+screen.x)*50+'%';label.style.top=(1-screen.y)*50+'%';
  node.append(label);
 }
}
function surface(points,material){
 const outline=new T.Shape(points.map(p=>new T.Vector2(...p)));
 return new T.Mesh(new T.ShapeGeometry(outline),material);
}
export function planarCut(group,meshes,boxes,lift,height){
 const section=new T.Group();
 for(const m of meshes){
  for(const polygon of (height===2.6?m.loft:m.sections)||[]){
   const wall=surface(polygon,new T.MeshBasicMaterial({color:0x38504e,side:T.DoubleSide}));
   wall.position.z=(2.7+lift)*m.level+height-.01;
   section.add(wall);
  }
 }
 for(const box of boxes){
  const z=box.level*2.7+height;
  const [x,y,h]=box.pos;
  if(Math.abs(h-z)>box.height/2)continue;
  const a=box.size[0]/2,b=box.size[1]/2;
  const panel=surface([[x-a,y-b],[x+a,y-b],[x+a,y+b],[x-a,y+b]],
   new T.MeshBasicMaterial({color:box.kind==='glass'?0x4897af:0xb76f40,side:T.DoubleSide}));
  panel.position.z=z+box.level*lift-.005;panel.userData=box;
  section.add(panel);
 }
 group.add(section);
}
export function pane(box,material,lift){
 const {axis,outline}=box.profile;
 const mesh=surface(outline,material);
 mesh.geometry.rotateX(Math.PI/2);
 if(axis===1)mesh.geometry.rotateZ(Math.PI/2);
 mesh.position.set(axis===1?box.pos[0]:0,axis===0?box.pos[1]:0,box.level*lift);
 mesh.userData=box;
 return mesh;
}
