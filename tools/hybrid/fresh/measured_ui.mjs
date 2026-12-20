import {compare,connect} from './contours.mjs';
import * as T from './three.module.js';
import {GLTFLoader} from './GLTFLoader.js';
const $=id=>document.getElementById(id);
const views={E:'Восток',S:'Юг',W:'Запад',N:'Север'};
const angles={E:0,S:Math.PI/2,W:Math.PI,N:-Math.PI/2};
const rooms={'Bedroom 1':'спальня 1','Bedroom 2':'спальня 2','Bathroom':'ванная','Open plan living':'общая комната'};
const kind={door:'дверь',glazed_door:'остеклённая дверь',window:'окно'};
const state={id:'lev3',draft:false,angle:.55,tilt:.29,mark:null};
const models={},scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,160);
let renderer,shown,selection;
const model=()=>models[state.id];
const draft=()=>state.draft&&state.id==='lev3';
const pressed=(button,y)=>button.setAttribute('aria-pressed',String(y));
function cameraView(w,h){
 const cottage=state.id==='lev3';
 const [x,y,z]=cottage?[6,5.48,10]:[17.2,5.2,7.2];
 const center=new T.Vector3(x/2,y/2,-z/2);
 const {angle,tilt}=state;
 const direction=new T.Vector3(Math.cos(angle)*Math.cos(tilt),Math.sin(tilt),Math.sin(angle)*Math.cos(tilt));
 camera.position.copy(center).addScaledVector(direction,60);
 camera.lookAt(center);camera.updateMatrixWorld();
 const lip=cottage?.53:.18,k=Math.min(x,z)/2;
 const pts=[new T.Vector3(k,y,-k),new T.Vector3(x-k,y,k-z)];
 for(const u of [-lip,x+lip])for(const v of [-z-lip,lip]){
  pts.push(new T.Vector3(u,-.24,v),new T.Vector3(u,3.13,v));
 }
 const box=new T.Box3().setFromPoints(pts.map(p=>p.applyMatrix4(camera.matrixWorldInverse)));
 const size=box.getSize(new T.Vector3()),mid=box.getCenter(new T.Vector3());
 const half=Math.max(size.x*h/w,size.y*h/Math.max(1,h-118))*.538;
 camera.left=mid.x-half*w/h;camera.right=mid.x+half*w/h;
 camera.top=mid.y+half;camera.bottom=mid.y-half;camera.updateProjectionMatrix();
}
function render(){
 const {clientWidth:w,clientHeight:h}=$('canvas');
 if(!shown||!w||!h)return;
 renderer.setSize(w,h,false);
 cameraView(w,h);renderer.render(scene,camera);
}
function highlight(mark){
 if(selection){
  scene.remove(selection);
  selection.geometry.dispose();selection.material.dispose();selection=null;
 }
 if(mark&&!draft()){
  const bounds=new T.Box3().setFromObject(mark).expandByScalar(.04);
  selection=new T.Box3Helper(bounds,0xdb5e27);scene.add(selection);
 }
}
function select(mark,align){
 state.mark=mark;compare(state.id,mark.userData.id);
 const o=mark.userData,window=o.kind==='window';
 if(align)state.angle=angles[o.side]+.27;
 $('current').textContent=o.id+' · '+views[o.side];
 $('room').textContent=kind[o.kind]+(o.room_schedule?' · '+rooms[o.room_schedule]:'');
 $('axis').textContent=o.offset+' мм';
 $('gap').textContent=o.gap===null?'не задан':o.gap+' мм';
 $('schedule').textContent=o.unit.join(' × ')+' мм';
 $('lowTitle').textContent=window?'Подоконник':'Порог';
 $('sill').textContent=window?o.sill+' мм':'условно 0 мм';
 $('head').textContent=((o.sill??o.assumed_sill)+o.unit[1])+' мм';
 let note='Ведомость, лист 0'+o.locator.schedule+'. ';
 if(o.leaf)note+='Полотно '+o.leaf.join(' × ')+' мм. В блок включена верхняя фрамуга. ';
 if(o.gap===null)note+='Вырез по ширине блока. Размер разрыва на плане не указан.';
 else if(o.width!==o.unit[0])note+='Разница ширины разрыва и блока '+(o.width-o.unit[0])+' мм. Блок показан по центру.';
 else note+='Ширина блока совпадает с разрывом на плане.';
 $('explain').textContent=note;
 for(const b of $('marks').children)pressed(b,b.textContent===o.id);
 highlight(mark);render();
}
const floor=new T.Mesh(new T.PlaneGeometry(80,80),new T.ShadowMaterial({opacity:.14}));
function light(){
 const sun=new T.DirectionalLight(0xfffaf3,2.1);
 sun.position.set(13,20,1);sun.target.position.set(5,0,-4);
 sun.castShadow=true;
 Object.assign(sun.shadow.camera,{left:-20,right:20,top:18,bottom:-18,near:.1,far:65});
 sun.shadow.camera.updateProjectionMatrix();sun.shadow.mapSize.set(1024,1024);
 floor.rotation.x=-Math.PI/2;floor.receiveShadow=true;
 for(const house of Object.values(models))house.traverse(o=>{
  if(o.isMesh)o.castShadow=true;
 });
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
 scene.add(floor,sun,sun.target,new T.HemisphereLight(0xfffcf8,0xe5edfa,1.95));
}
function display(){
 if(shown)scene.remove(shown);
 floor.position.y=draft()?-.216:-.002;
 shown=draft()?models.sketch:model();scene.add(shown);
 $('comparison').hidden=draft();$('detail').hidden=draft();$('guess').hidden=!draft();
 $('guide').textContent=draft()?'Поверните эскиз и сравните с ведомостью.':'Тяните для поворота. Нажмите на окно или дверь.';
 $('download').href=(draft()?'cottage':state.id)+'.glb';
 $('download').download=draft()?'Cottage-sketch.glb':state.id+'-schedule.glb';
 pressed($('measured'),!draft());pressed($('draft'),draft());
 highlight(state.mark);render();
}
function reset(){
 state.angle=state.id==='lev3'?.59:1.04;
 state.tilt=.28;render();
}
function choose(id){
 Object.assign(state,{id,draft:false,mark:null});
 const cottage=id==='lev3';
 $('layers').hidden=!cottage;
 pressed($('lev2'),!cottage);pressed($('lev3'),cottage);
 $('title').textContent=cottage?'Tasmanian Cottage':'Tasmanian Homestead';
 $('source').href=model().userData.reference;
 $('dimensions').textContent=cottage?'10 × 6 м  ·  5 окон и 2 двери':'17,2 × 7,2 м  ·  10 окон и 3 двери';
 $('caveat').textContent=cottage?'Подъём крыши принят 2353 мм. В листах есть вторая величина 2333 мм.':'Подъём крыши 2188 мм. План и фасад имеют разные номера редакций.';
 const marks=model().children.filter(n=>n.userData.unit);
 $('marks').replaceChildren();
 for(const mark of marks){
  const b=document.createElement('button');
  b.textContent=mark.userData.id;b.onclick=()=>select(mark,true);
  $('marks').append(b);
 }
 display();reset();select(marks[0],false);
}
function pick(e){
 if(draft())return;
 const b=renderer.domElement.getBoundingClientRect();
 const v=new T.Vector2((e.clientX-b.left)*2/b.width-1,1-(e.clientY-b.top)*2/b.height);
 const r=new T.Raycaster();r.setFromCamera(v,camera);
 const part=r.intersectObject(shown,true)[0]?.object;
 if(part?.userData.mark)select(part.parent,false);
}
function drag(canvas){
 let start;
 canvas.onpointerdown=e=>{
  canvas.setPointerCapture(e.pointerId);
  start={x:e.clientX,y:e.clientY,a:state.angle,t:state.tilt};
 };
 canvas.onpointermove=e=>{
  if(!start)return;
  state.angle=start.a+(e.clientX-start.x)*.012;
  state.tilt=T.MathUtils.clamp(start.t+(e.clientY-start.y)*.006,.015,1.22);
  render();
 };
 canvas.onpointerup=e=>{
  if(start&&Math.hypot(e.clientX-start.x,e.clientY-start.y)<5)pick(e);
  start=null;
 };
 canvas.onpointercancel=()=>{start=null};
}
async function boot(){
 const loader=new GLTFLoader();
 for(const key of ['lev3','lev2','sketch']){
  const name=key==='sketch'?'cottage':key;
  models[key]=(await loader.loadAsync(name+'.glb')).scene;
 }
 renderer=new T.WebGLRenderer({antialias:true,alpha:true});
 renderer.setPixelRatio(Math.min(2,devicePixelRatio));
 $('canvas').append(renderer.domElement);
 light();
 $('left').onclick=()=>{state.angle-=Math.PI/4;render()};
 $('right').onclick=()=>{state.angle+=Math.PI/4;render()};
 $('zero').onclick=reset;
 $('lev2').onclick=()=>choose('lev2');$('lev3').onclick=()=>choose('lev3');
 for(const k of ['draft','measured'])$(k).onclick=()=>{state.draft=k==='draft';display()};
 drag(renderer.domElement);new ResizeObserver(render).observe($('canvas'));
 await connect(name=>select(model().getObjectByName(name),true));
 choose(location.hash==='#lev2'?'lev2':'lev3');$('status').hidden=true;
 if(location.hash==='#comparison')$('comparison').scrollIntoView();
}
boot().catch(e=>{$('status').textContent='Ошибка просмотра. '+e.message;console.error(e)});
