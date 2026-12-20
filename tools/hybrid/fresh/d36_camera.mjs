import * as T from './three.module.js';
import {build,sunlight,point} from './volume_mesh.mjs';

export const faceView=[0,5,4,2,2,2];
export const views=['Объём','Обратный вид','Спереди','Справа','Сзади','Слева','Сверху'];
export function cameraView(h,index){
 if(index===7)index=faceView[h.id];
 if(index<2)return [h.angle+index*Math.PI,h.id===5?.26:.37];
 if(index===6)return [0,Math.PI/2-.0001];
 return [(index-2)*Math.PI/2,.001];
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
