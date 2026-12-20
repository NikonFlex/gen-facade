import * as T from './three.module.js';

// Изометрическая схема. Длины в шагах, толщина условная.
function frame(scene,height,cells){
 const unit=new T.BoxGeometry(1,1,1);
 const mats=new Map();
 function put(x,y,z,dx,dy,dz,color){
  if(!mats.has(color))mats.set(color,new T.MeshLambertMaterial({color}));
  const block=new T.Mesh(unit,mats.get(color));
  block.scale.set(dx,dy,dz);block.position.set(x,y,z);
  scene.add(block);return block;
 }
 const timber=0x6a5341;
 put(9,1.5,-.06,18.1,3.1,.12,0xcac9b9);
 for(let i=0;i<=36;i++){
  put(i/2,1.5,height+.04,.05,3.09,.08,timber);
 }
 for(let i=0;i<=18;i++)for(let j=0;j<=3;j++){
  if(j===0||j===3||i===0||i===18)put(i,j,height/2,.055,.055,height,timber);
 }
 const marked=[];
 cells.forEach(cell=>{
  const [x,y]=cell.pos;
  const [dx,dy]=cell.horizontal?[.94,.09]:[.09,.94];
  const color={panel:0xe9a04e,gap:0x5ca7ac,unknown:0x959590}[cell.type];
  const block=put(x,y,height/2,dx,dy,.22,color);
  block.userData={id:cell.id,normal:block.material};
  marked.push(block);
 });
 return marked;
}

export function mount(view,dimension,cells,select){
 const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,120);
 const renderer=new T.WebGLRenderer({antialias:true,alpha:true});
 renderer.setPixelRatio(Math.min(window.devicePixelRatio,2));
 const sun=new T.DirectionalLight(0xfff9f2,1.85);
 sun.position.set(-5,-9,17);
 scene.add(sun,new T.HemisphereLight(0xffffff,0xdfd5c7,2.1));
 const marks=frame(scene,dimension,cells);
 const active=new T.MeshBasicMaterial({color:0xf34924});
 const bounds=new T.Box3().setFromObject(scene);
 const center=bounds.getCenter(new T.Vector3());
 let angle=-1.24,tilt=.56,down=null;
 function paint(){
  const ratio=view.clientWidth/view.clientHeight;
  const w=Math.abs(18.1*Math.sin(angle))+Math.abs(3.1*Math.cos(angle));
  const d=Math.abs(18.1*Math.cos(angle))+Math.abs(3.1*Math.sin(angle));
  const size=Math.max(w/ratio,(dimension+.26)*Math.cos(tilt)+d*Math.sin(tilt))*.56;
  Object.assign(camera,{left:-size*ratio,right:size*ratio,top:size,bottom:-size});
  camera.up.set(0,0,1);
  camera.position.set(Math.cos(angle)*Math.cos(tilt),Math.sin(angle)*Math.cos(tilt),Math.sin(tilt))
    .multiplyScalar(44).add(center);
  camera.lookAt(center);camera.updateProjectionMatrix();renderer.render(scene,camera);
 }
 const el=renderer.domElement;
 view.replaceChildren(el);
 new ResizeObserver(()=>{
  renderer.setSize(view.clientWidth,view.clientHeight);paint();
 }).observe(view);
 el.onpointerdown=e=>{
  el.setPointerCapture(e.pointerId);down={x:e.clientX,y:e.clientY,angle,tilt};
 };
 el.onpointermove=e=>{
  if(!down)return;
  angle=down.angle-(e.clientX-down.x)*.009;
  tilt=Math.min(1.47,Math.max(.05,down.tilt+(e.clientY-down.y)*.009));
  paint();
 };
 el.onpointercancel=()=>{down=null};
 el.onpointerup=e=>{
  const click=down&&Math.hypot(e.clientX-down.x,e.clientY-down.y)<4;
  down=null;
  if(!click)return;
  const ray=new T.Raycaster(),rect=el.getBoundingClientRect();
  ray.setFromCamera({x:e.offsetX/rect.width*2-1,y:1-e.offsetY/rect.height*2},camera);
  const target=ray.intersectObjects(scene.children,false)[0]?.object.userData.id;
  if(target)select(target);
 };
 return (id,side)=>{
  for(const block of marks)block.material=block.userData.id===id?active:block.userData.normal;
  if(side){
   angle={top:Math.PI/2,bottom:-Math.PI/2,left:Math.PI,right:0,home:-1.24}[side];
   tilt=side==='home'?.56:.03;
  }
  paint();
 };
}
