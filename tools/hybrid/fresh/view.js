import * as T from './three.module.js';
import {compare,describe,frameInfo,scheduleInfo} from './evidence.js?v=5';
import {addRoof,clearRoof} from './roof.js?v=5';
import {addBim,roomLabels,planarCut,pane} from './bim.js?v=4';
const $=id=>document.getElementById(id);
const houses=[await (await fetch('skr.json')).json(),await (await fetch('kit.json')).json(),...await (await fetch('tiny.json')).json(),...await (await fetch('lev.json')).json(),...await (await fetch('demo.json')).json()];
const view=$('view'), level=$('level'), spread=$('spread'), home=$('home');
const buttons=[...document.querySelectorAll('#views button:not(#reset)')];
const engine=new T.WebGLRenderer({antialias:true,alpha:true});
engine.setPixelRatio(Math.min(window.devicePixelRatio,2));
view.append(engine.domElement);
const scene=new T.Scene(),group=new T.Group(),cam=new T.OrthographicCamera(-1,1,1,-1,.1,500);
scene.add(group,new T.HemisphereLight(0xfffaf1,0xc0d5df,1.8));
const sun=new T.DirectionalLight(0xfff9ef,1.85);
sun.position.set(-6,-9,14);scene.add(sun);
const unit=new T.BoxGeometry(),edge=new T.EdgesGeometry(unit),line=new T.LineBasicMaterial({color:0x516861,transparent:true,opacity:.43});
const colors={outside:0xf7f1e2,inside:0xccc6b8,glass:0x4897af,door:0xb76f40,floor:0xe9e5d8,active:0xff9f16};
const mats=Object.fromEntries(Object.entries(colors).map(([k,color])=>[k,new T.MeshLambertMaterial({color,side:T.DoubleSide})]));
const cutColor=new T.MeshBasicMaterial({color:0x38504e});
function cutBlock(box,height){
 if(Math.abs(box.pos[2]-height)>=box.size[2]/2)return;
 const mesh=new T.Mesh(unit,box.id?mats[box.kind]:cutColor);
 mesh.position.set(box.pos[0],box.pos[1],height-.02);
 mesh.scale.set(box.size[0],box.size[1],.01);
 mesh.userData=box;group.add(mesh);
}
const ray=new T.Raycaster(),center=new T.Vector3(),size=new T.Vector3();
let model,angle=-1.05,tilt=.60,zoom=1,mode=0,down=null,selected=null;
function block(box){
 const mesh=new T.Mesh(unit,mats[box.kind]);
 mesh.userData=box;mesh.position.fromArray(box.pos);mesh.scale.fromArray(box.size);
 if(box.schedule?.leaf){
  const transom=new T.Mesh(unit,mats.glass),leaf=box.schedule.leaf[1]/1000;
  const frame=box.height-leaf;
  mesh.scale.z=leaf;mesh.position.z-=frame/2;
  transom.scale.z=frame/leaf;transom.position.z=box.height/(2*leaf);
  transom.add(new T.LineSegments(edge,line));mesh.add(transom);
 }
 if(box.id){const axis=box.size[0]<box.size[1]?'x':'y';mesh.scale[axis]*=.22}
 mesh.position.z+=spread.checked?box.level*model.pitch:0;
 if(model.origin!=='schedule'||box.id)mesh.add(new T.LineSegments(edge,line));
 group.add(mesh);
}
function draw(){
 const w=view.clientWidth,h=view.clientHeight;
 engine.setSize(w,h,false);
 const dir=new T.Vector3(Math.cos(angle)*Math.cos(tilt),Math.sin(angle)*Math.cos(tilt),Math.sin(tilt));
 cam.up.set(0,0,1);if(mode===1)cam.up.set(0,1,0);
 cam.position.copy(center).addScaledVector(dir,100);cam.lookAt(center);cam.updateMatrixWorld();
 const right=new T.Vector3().setFromMatrixColumn(cam.matrixWorld,0),up=new T.Vector3().setFromMatrixColumn(cam.matrixWorld,1);
 function extent(axis){return Math.abs(axis.x)*size.x+Math.abs(axis.y)*size.y+Math.abs(axis.z)*size.z}
 const half=Math.max(extent(right)*h/w,extent(up))*.57/zoom;
 cam.left=-half*w/h;cam.right=-cam.left;cam.top=half;cam.bottom=-half;cam.updateProjectionMatrix();engine.render(scene,cam);
 roomLabels(mode===1&&model.meshes?model.rooms.filter(r=>r.level===+level.value):[],cam);
}
function rebuild(){
 if(selected)selected.material=selected.userData.original;
 for(const child of group.children)if(child.userData.profile)child.geometry.dispose();
 clearRoof(group);group.clear();$('jump').hidden=$('evidence').hidden=true;selected=null;$('info').textContent='Нажмите на окно или дверь для проверки размеров.';
 if(mode===1&&level.value==='all')level.value='0';
 const visible=b=>level.value==='all'||b.level===+level.value;
 const rooms=model.rooms.filter(visible),boxes=model.boxes.filter(visible);
 const lift=spread.checked?model.pitch:0;
 const tiny=model.origin==='framing';
 $('slice').hidden=mode!==1||!tiny;
 const height=tiny?Number($('slice').value):(model.roof?1.65:1.35);
 const slice=(model.pitch+lift)*Number(level.value)+height;
 engine.clippingPlanes=mode===1?[new T.Plane(new T.Vector3(0,0,-1),slice)]:[];
 if(model.meshes){
  const shown=addBim(group,model.meshes.filter(visible),lift);
  shown.visible=!(tiny&&mode===1);
 }
 for(const r of rooms.filter(r=>r.cell)){
  const {x,y,w,h}=r.cell;block({pos:[x+w/2,y+h/2,r.level*model.pitch-.025],size:[w,h,.05],kind:'floor',level:r.level});
 }
 if(model.meshes){
  if(mode===1)planarCut(group,model.meshes.filter(visible),boxes,lift,height);
  else boxes.forEach(b=>group.add(pane(b,mats[b.kind],lift)));
 }else if(model.origin==='schedule'&&mode===1)boxes.forEach(b=>cutBlock(b,height));
 else boxes.forEach(block);
 if(model.roof&&mode!==1&&level.value!=='0')addRoof(group,model.roof,spread.checked?model.pitch:0);
 const bounds=new T.Box3().setFromObject(group);bounds.getCenter(center);bounds.getSize(size);
 $('facts').textContent='Окон — '+boxes.filter(b=>b.kind==='glass').length+' · дверей — '+boxes.filter(b=>b.kind==='door').length+(model.origin==='framing'?' · каркас':model.roof?' · '+[model.roof.width,model.roof.depth].map(v=>v.toLocaleString('ru-RU')).join(' × ')+' м':' · помещений — '+rooms.length);
 if(tiny&&mode===1){
  const count=boxes.filter(b=>b.kind==='glass'&&b.sill<=height&&height<b.sill+b.height).length;
  $('facts').textContent='Сечение пересекает '+count+' из '+boxes.filter(b=>b.kind==='glass').length+' окон.';
 }
 draw();
}
function preset(i){
 $('note').hidden=i!==0;
 mode=i;zoom=1;angle=[-1.05,-Math.PI/2,-Math.PI/2,0,Math.PI/2,Math.PI][i];tilt=[.6,Math.PI/2,0,0,0,0][i];
 if(mode===1&&level.value==='all')level.value='0';
 buttons.forEach((b,j)=>b.classList.toggle('on',i===j));rebuild();
}
function load(){
 model=houses[home.selectedIndex];$('title').textContent=model.title;$('source').href=model.source;
 level.replaceChildren(new Option('Все этажи','all'),...Array.from({length:model.levels},(_,i)=>new Option('Этаж '+(i+1),i)));
 $('slice').value='1.35';describe(model);
 buttons.slice(2).forEach((b,i)=>b.textContent=(model.origin==='framing'?['Перед','Справа','Сзади','Слева']:model.roof?model.walls.slice(0,4).map(w=>({E:'Восток',S:'Юг',N:'Север',W:'Запад'})[w.id]):['−Y','+X','+Y','−X'])[i]);
 spread.checked=false;spread.disabled=model.levels<2;preset(0);
}
function inspect(e){
 const r=view.getBoundingClientRect();
 ray.setFromCamera(new T.Vector2((e.clientX-r.left)/r.width*2-1,1-(e.clientY-r.top)/r.height*2),cam);
 const hits=ray.intersectObjects(group.children.filter(o=>o.visible),true);
 const hit=hits.find(h=>h.object.isMesh&&engine.clippingPlanes.every(p=>p.distanceToPoint(h.point)>=0));
 const picked=hit?.object;
 if(picked?.userData.id)select(picked);
 else if(picked?.parent.userData.schedule)select(picked.parent);
}
function select(object){
 if(selected)selected.material=selected.userData.original;
 selected=object;selected.userData={...selected.userData,original:selected.material};selected.material=mats.active;
 const b=selected.userData, info=$('info');info.replaceChildren();
 const text=b.schedule?scheduleInfo(b):b.frame_data?frameInfo(b):b.observation?compare(model,b):[(b.kind==='glass'?'Окно ':'Дверь ')+b.id+' · '+b.wall,
 (b.profile&&!b.profile.rectangular?'Габарит непрямоугольного проёма ':'Размер ')+Math.round(b.width*1000)+' × '+Math.round(b.height*1000)+' мм',
 'Низ от пола '+Math.round(b.sill*1000)+' мм · этаж '+(b.level+1),
 ...(b.profile?['Площадь проёма '+b.profile.area_m2.toFixed(3)+' м²']:[]),
 b.rooms.map(id=>model.rooms.find(r=>r.id===id)?.name||id).join(' / '),
 model.meshes?(b.flags.length?'Требует проверки':'Комната сверена с геометрией IFC'):
 b.dxf==='matched'?'Горизонталь сверена с DXF':'Только JSON'];
 text.forEach((t,i)=>{const a=document.createElement(i?'p':'h2');a.textContent=t;info.append(a)});draw();
}
$('probe').onclick=()=>{
 level.value='all';spread.checked=false;preset(4);
 select(group.children.find(m=>m.userData.id==='N2.1'));
 $('evidence').scrollIntoView({behavior:'smooth'});
};
const canvas=engine.domElement;
canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);down=[e.clientX,e.clientY,angle,tilt]};
canvas.onpointermove=e=>{if(!down)return;
 const dx=e.clientX-down[0],dy=e.clientY-down[1];if(Math.hypot(dx,dy)<4)return;
 const plan=mode===1;mode=0;if(plan)rebuild();buttons.forEach((b,i)=>b.classList.toggle('on',!i));angle=down[2]-dx*.008;tilt=Math.min(1.54,Math.max(-.1,down[3]+dy*.008));draw()};
canvas.onpointerup=e=>{if(down&&Math.hypot(e.clientX-down[0],e.clientY-down[1])<4)inspect(e);down=null};
canvas.onpointercancel=()=>down=null;
canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.6,Math.min(4,zoom*Math.exp(-e.deltaY*.001)));draw()};
buttons.forEach((b,i)=>b.onclick=()=>preset(i));$('reset').onclick=load;
houses.forEach((h,i)=>home.add(new Option((i+1)+' · '+h.levels+' эт. · '+(h.origin==='framing'?h.title:h.title.split(' ').slice(0,3).join(' ')),i)));
const initialHouse=new URLSearchParams(location.search).get('house');
const first=houses.findIndex(h=>h.id===initialHouse);
if(first>=0)home.selectedIndex=first;
home.onchange=()=>{
 const link=new URL(location.href);
 link.searchParams.set('house',houses[home.selectedIndex].id);
 history.replaceState(null,'',link);load();
};level.onchange=spread.onchange=$('slice').onchange=rebuild;new ResizeObserver(draw).observe(view);load();
