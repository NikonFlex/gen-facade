import * as T from './three.module.js';

// Открытые скаты без предположения о толщине кровельного пирога.
export function addRoof(group,roof,lift){
 const {width:w,depth:d,ridge:r,eave:e,overhang:o,thickness:t}=roof;
 const z=e-o*(r-e)*2/d;
 const top=new T.Group();
 function mesh(coords,color){
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(coords.flat(),3));
  g.computeVertexNormals();
  const panel=new T.Mesh(g,new T.MeshLambertMaterial({color,side:T.DoubleSide}));
  panel.add(new T.LineSegments(new T.EdgesGeometry(g),new T.LineBasicMaterial({color:0x47615e})));
  top.add(panel);
 }
 for(const y of [-o,d+o]){
  const a=[-o,y,z],b=[w+o,y,z],c=[w+o,d/2,r],h=[-o,d/2,r];
  mesh([a,b,c,a,c,h],0x526667);
 }
 for(const pair of [[0,t],[w-t,w]]){
  const [[a,b,c],[i,j,k]]=pair.map(x=>[[x,0,e],[x,d,e],[x,d/2,r]]);
  mesh([a,b,c,i,j,k,a,b,j,a,j,i],0xf7f1e2);
 }
 top.position.z=lift;group.add(top);
}
export function clearRoof(group){
 for(const child of group.children){
  if(child.isGroup)child.traverse(o=>{o.geometry?.dispose();o.material?.dispose()});
 }
}
