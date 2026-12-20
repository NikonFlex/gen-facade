import * as T from './three.module.js';
import {solid,skin,palette} from './drawing.mjs';

function makeMesh(points,material,id){
 const g=new T.BufferGeometry();
 g.setAttribute('position',new T.Float32BufferAttribute(points.flat(),3));
 g.computeVertexNormals();
 const v=new T.Mesh(g,material);
 v.userData.id=id;
 v.castShadow=v.receiveShadow=true;
 return v;
}
function materials(key){
 const tones={...palette(key),base:'#d6cdbd',ground:'#f7f5ef'};
 return Object.fromEntries(Object.entries(tones).map(([k,color])=>[k,new T.MeshStandardMaterial({
  color,side:T.DoubleSide,roughness:k==='glass'?.21:.87,metalness:k==='glass'?.08:0
 })]));
}
export function build(model,view){
 const group=new T.Group(),mats=materials(view.palette);
 const {width:w,depth:d}=model;
 const slabs=[[w+.1,d+.1,.16,-.08,'base'],[w+1,d+1,.05,-.185,'ground']];
 for(const [a,b,c,z,k] of slabs){
  const plinth=new T.Mesh(new T.BoxGeometry(a,b,c),mats[k]);
  plinth.position.set(w/2,d/2,z);plinth.receiveShadow=true;group.add(plinth);
 }
 for(const row of model.faces){
  for(const p of row.parts){
   const active=p.id&&p.id===view.selected;
   const mat=active&&p.kind==='frame'?mats.active:mats[p.kind];
   group.add(makeMesh(solid(model,row,p),mat,p.id));
  }
 }
 for(const pts of model.roof){
  const top=pts.map(([x,y,z])=>[x,y,z+.125]);
  group.add(makeMesh(skin(top,pts),mats.roof,null));
 }
 group.userData.mats=mats;
 return group;
}
function studio(engine){
 const scene=new T.Scene(),sun=new T.DirectionalLight(0xfffaf3,2.1);
 sun.position.set(1,-12,16);
 Object.assign(sun.shadow.camera,{left:-22,right:22,top:22,bottom:-22,near:.1,far:80});
 sun.shadow.mapSize.set(1024,1024);sun.shadow.normalBias=.018;sun.shadow.bias=-.00015;
 sun.castShadow=true;
 engine.shadowMap.enabled=true;engine.shadowMap.type=T.PCFSoftShadowMap;
 scene.add(sun,new T.HemisphereLight(0xfffbf4,0xe2e4ff,1.87));
 return scene;
}
function cameraFor(model,viewport,settings){
 const {width:w,depth:d,ridge:r}=model,{angle,tilt,zoom}=settings;
 const a=viewport.clientWidth/viewport.clientHeight;
 const dir=new T.Vector3(Math.cos(angle)*Math.cos(tilt),Math.sin(angle)*Math.cos(tilt),Math.sin(tilt));
 const camera=new T.OrthographicCamera(-1,1,1,-1,.1,180);
 const center=new T.Vector3(w/2,d/2,r/2);
 camera.up.set(0,0,1);camera.position.copy(center).addScaledVector(dir,70);
 camera.lookAt(center);camera.updateMatrixWorld();
 const pts=model.roof.flat().concat([[-.5,-.5,-.3],[w+.5,-.5,-.3],[w+.5,d+.5,-.3],[-.5,d+.5,-.3]]);
 const box=new T.Box3().setFromPoints(pts.map(p=>new T.Vector3(...p).applyMatrix4(camera.matrixWorldInverse)));
 const size=box.getSize(new T.Vector3()),c=box.getCenter(new T.Vector3());
 const half=Math.max(size.x/a,size.y+.15)*.59/zoom;
 camera.left=c.x-half*a;camera.right=c.x+half*a;camera.top=c.y+half;camera.bottom=c.y-half;
 camera.updateProjectionMatrix();return camera;
}
function select(e,camera,group){
 const b=e.currentTarget.getBoundingClientRect();
 const v=new T.Vector2((e.clientX-b.left)*2/b.width-1,1-(e.clientY-b.top)*2/b.height);
 const ray=new T.Raycaster();
 ray.setFromCamera(v,camera);
 return ray.intersectObjects(group.children,false)[0]?.object.userData.id;
}
function gestures(canvas,s,handlers){
 let down;
 canvas.onpointerdown=e=>{
  down={x:e.clientX,y:e.clientY,a:s.angle,t:s.tilt};
  canvas.setPointerCapture(e.pointerId);
 };
 canvas.onpointermove=e=>{
  if(!down)return;
  s.angle=down.a-(e.clientX-down.x)*.008;
  s.tilt=Math.min(1.48,Math.max(.025,down.t+(e.clientY-down.y)*.007));
  handlers.draw();
 };
 canvas.onpointerup=e=>{
  if(down&&Math.hypot(e.clientX-down.x,e.clientY-down.y)<4)handlers.pick(e);
  down=null;
 };
 canvas.onpointercancel=()=>{down=null};
 canvas.onwheel=e=>{
  e.preventDefault();
  s.zoom=Math.max(.6,Math.min(3,s.zoom*Math.exp(-e.deltaY*.001)));
  handlers.draw();
 };
}
export function mount(viewport,onSelect){
 const engine=new T.WebGLRenderer({antialias:true,alpha:true});
 engine.setPixelRatio(Math.min(2,window.devicePixelRatio));
 viewport.append(engine.domElement);
 const scene=studio(engine);
 const settings={angle:-1.02,tilt:.4,zoom:1};
 let model,group,camera;
 function draw(){
  if(!model||!viewport.clientWidth||!viewport.clientHeight)return;
  engine.setSize(viewport.clientWidth,viewport.clientHeight,false);
  camera=cameraFor(model,viewport,settings);
  engine.render(scene,camera);
 }
 gestures(engine.domElement,settings,{draw,pick:e=>{const id=select(e,camera,group);if(id)onSelect(id)}});
 new ResizeObserver(draw).observe(viewport);
 function show(next,view){
  if(group){
   scene.remove(group);
   group.children.forEach(v=>v.geometry.dispose());
   Object.values(group.userData.mats).forEach(m=>m.dispose());
  }
  model=next;group=build(next,view);scene.add(group);draw();
 }
 function aim(side){
  settings.angle={S:-Math.PI/2,E:0,N:Math.PI/2,W:Math.PI}[side]??-1.02;
  settings.zoom=1;settings.tilt=side ? .025 : .4;draw();
 }
 return {show,aim};
}
