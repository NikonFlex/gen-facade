import * as T from './three.module.js';
import {build} from './volume_mesh.mjs';

export const faceView=[0,5,4,2,2,2];
export const views=['Объём','Обратный вид','Спереди','Справа','Сзади','Слева','Сверху'];
export function cameraView(h,index){
 if(index===7)index=faceView[h.id];
 if(index<2)return [h.angle+index*Math.PI,h.id===5?.26:.37];
 if(index===6)return [0,Math.PI/2-.0001];
 return [(index-2)*Math.PI/2,.001];
}
function sunlight(){
 const sun=new T.DirectionalLight('#fff0d6',2.24);
 sun.position.set(13,23,16);
 sun.castShadow=true;
 Object.assign(sun.shadow.camera,{left:-16,right:16,top:16,bottom:-16,near:1,far:65});
 sun.shadow.mapSize.set(2048,2048);
 sun.shadow.normalBias=.018;
 sun.shadow.bias=-.00015;
 return sun;
}
function bounds(h){
 const pts=h.parts.flatMap(p=>p.points.flatMap(([x,z])=>[p.y,p.Y].map(v=>new T.Vector3(x,v,z))));
 for(const p of h.parts){
  const [type,a,b]=p.roof;
  if(type==='ridge'||type==='shed')for(const z of [p.z,p.Z]){
   const x=type==='ridge'?p.x+(p.X-p.x)*a:a>0?p.X:p.x;
   pts.push(new T.Vector3(x,p.Y+(b||Math.abs(a)),z));
  }
  if(type==='pyramid')pts.push(new T.Vector3(0,p.Y+a,3));
 }
 return pts;
}
function point(camera,h,[theta,phi,zoom=1],aspect){
 camera.position.set(42*Math.sin(theta)*Math.cos(phi),42*Math.sin(phi),42*Math.cos(theta)*Math.cos(phi));
 camera.lookAt(0,0,0);
 camera.updateMatrixWorld();
 const box=new T.Box3().setFromPoints(bounds(h).map(p=>p.applyMatrix4(camera.matrixWorldInverse)));
 const center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3());
 const extent=Math.max((size.x+3.3)/aspect,size.y+3.5)/zoom;
 camera.left=center.x-extent*aspect/2;
 camera.right=center.x+extent*aspect/2;
 camera.top=center.y+extent/2;
 camera.bottom=center.y-extent/2;
 camera.updateProjectionMatrix();
}
export function studio(canvas){
 const renderer=new T.WebGLRenderer({canvas,antialias:true,preserveDrawingBuffer:true});
 renderer.shadowMap.enabled=true;
 renderer.shadowMap.type=T.PCFSoftShadowMap;
 renderer.shadowMap.autoUpdate=false;
 const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,140);
 scene.background=new T.Color('#e8eadc');
 scene.add(sunlight(),new T.HemisphereLight('#f0f8ff','#b3ac95',1.73));
 let model,h;
 function set(home,white,clear=false){
  if(model){
   scene.remove(model);
   for(const m of model.children){m.geometry.dispose();m.material.dispose()}
  }
  h=home;
  model=build(h,clear?'clear':true,white);
  scene.add(model);
  renderer.shadowMap.needsUpdate=true;
 }
 function draw(view,w,d){
  if(canvas.width!==w||canvas.height!==d)renderer.setSize(w,d,false);
  point(camera,h,view,w/d);
  renderer.render(scene,camera);
 }
 return {set,draw};
}
