import * as T from './three.module.js';
import {addRoof} from './roof.js';

const $=id=>document.getElementById(id);
const [old,now]=await Promise.all(['skr','wing'].map(async name=>{
 const response=await fetch(name+'.json');
 if(!response.ok)throw Error('Нет данных '+name);
 return response.json();
}));
const root=$('stage'),engine=new T.WebGLRenderer({antialias:true,alpha:true});
engine.setPixelRatio(Math.min(window.devicePixelRatio,2));root.append(engine.domElement);
const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,300);
const center=new T.Vector3(8.15,4.7,3.8),unit=new T.BoxGeometry(),edges=new T.EdgesGeometry(unit);
const colors={outside:0xf4f0e2,addition:0xe9c280,glass:0x529cb6,door:0xbc7441,deck:0xad804d,
 rail:0x66c0bc,bar:0xf5ebca,cut:0x254540};
const mats=Object.fromEntries(Object.entries(colors).map(([k,color])=>[k,new T.MeshLambertMaterial({
 color,transparent:k==='rail',opacity:k==='rail'?.34:1,depthWrite:k!=='rail'})]));
const pen=new T.LineBasicMaterial({color:0x355452,transparent:true,opacity:.73});
const sun=new T.DirectionalLight(0xfffaf0,1.8);
sun.position.set(12,4,14);scene.add(sun,new T.HemisphereLight(0xfffcf4,0xc0d5df,1.65));
function mesh(g,size,pos,kind,outline){
 const m=new T.Mesh(unit,mats[kind]);m.scale.fromArray(size);m.position.fromArray(pos);
 if(outline)m.add(new T.LineSegments(edges,pen));g.add(m);
}
function part(g,b,addition,cut){
 const size=b.size.slice(),at=b.pos.slice();
 let kind=addition&&b.kind==='outside'?'addition':b.kind;
 if(cut){
  if(Math.abs(at[2]-1.65)>=size[2]/2)return;
  at[2]=0;size[2]=.04;
  if(kind==='outside')kind='cut';
 }
 const width=size[0]>size[1]?0:1;
 if(b.id&&!cut)size[1-width]*=.24;
 mesh(g,size,at,kind,Boolean(b.id)||['rail','deck'].includes(kind));
 const n=b.observation?.divisions??1;
 for(let i=1;i<n;i++){
  const bar=size.slice(),pos=at.slice();
  pos[width]+=(i/n-.5)*size[width];bar[width]=.046;bar[1-width]+=.012;
  mesh(g,bar,pos,'bar',false);
 }
}
function build(mode,cut){
 const g=new T.Group();
 for(const b of (mode?now.main:old.boxes))part(g,b,false,cut);
 if(mode===1)for(const b of now.wing)part(g,b,true,cut);
 // Только фон за проёмами в режиме разбора. Не даём западной двери просвечивать.
 if(mode===2&&!cut){
  for(const {gap:[lo,hi]} of Object.values(now.audit.plan_changes)){
   const h=now.audit.assumed_passage_height;
   mesh(g,[.005,hi-lo,h],[12.48,(lo+hi)/2,h/2],'cut',false);
  }
 }
 if(!cut)addRoof(g,now.roof,0);
 scene.add(g);return g;
}
const groups=Array.from({length:6},(_,i)=>build(i%3,i>=3));
let phase=1,pose=0,angle=-.60,tilt=.43,drag=null;
function draw(){
 const w=root.clientWidth,h=root.clientHeight;
 engine.setSize(w,h,false);
 const cut=pose===4,dir=new T.Vector3(Math.cos(angle)*Math.cos(tilt),Math.sin(angle)*Math.cos(tilt),Math.sin(tilt));
 camera.up.set(0,cut?1:0,cut?0:1);camera.position.copy(center).addScaledVector(dir,100);
 camera.lookAt(center);camera.updateMatrixWorld();
 function extent(i){
  const v=new T.Vector3().setFromMatrixColumn(camera.matrixWorld,i);
  return 17.4*Math.abs(v.x)+10.5*Math.abs(v.y)+8.1*Math.abs(v.z);
 }
 const half=Math.max(extent(0)*h/w,extent(1))*.58;
 camera.left=-half*w/h;camera.right=-camera.left;camera.top=half;camera.bottom=-half;camera.updateProjectionMatrix();
 groups.forEach((g,i)=>{g.visible=i===phase+(cut?3:0)});
 engine.render(scene,camera);
}
function notes(){
 const {before,after,east_projection:overlap}=now.audit;
 const percentage=id=>Math.round(overlap[id].after.railing*100)+'%';
 $('count').textContent=(phase?after:before)+' наружных проёмов'+(phase===2?' · 3 скрыты':'');
 $('heading').textContent=['Исходный дом','Три новых блока','Два прохода'][phase];
 $('detail').textContent=[
  'На востоке внизу три проёма. Средний расположен у самого пола. Верхняя дверь уже показана на плане этой стадии.',
  'Веранда занимает 4 × 5,62 м. Два старых проёма вошли внутрь дома. На трёх новых стенах по одному остеклённому блоку.',
  'Веранда скрыта. Средний проём расширен на 30 см, соседний смещён почти на 7 см. Тёмным отмечены проходы с условной высотой 2,40 м. Заполнение неизвестно.'
 ][phase];
 $('region').textContent=['Связь с участком','Вид с востока','Главный вход','Южная стена','Срез на 1,65 м'][pose];
 $('fact').textContent=[
  'Улица проходит с запада. Главный вход расположен на севере, к нему ведёт пандус. Сторона улицы сама по себе не определяет вход.',
  phase===0?'При появлении веранды средний и правый проёмы внизу окажутся внутри дома. Для сравнения смените стадию.':'В проекции ограждение пересекает '+percentage('E2.2')+' верхней двери и '+percentage('E2.3')+' окна справа. Стекло вынесено на 4 м, доля пересечения не измеряет потерю света.',
  'На новом фасаде дверь и два соседних окна смещены на 51–60 мм. На планах оси сохранены. Здесь выбраны координаты планов.',
  'На южной стороне веранды показан трёхсекционный выход. На противоположной стене веранды три высоко расположенные рамы.',
  'Север сверху. Показаны только стены оболочки и их заполнения. В режиме открытого стыка видны ширины обоих проходов.'
 ][pose];
 $('note').textContent=pose===0?'Потяните, чтобы повернуть дом':pose===4?'Север ↑  ·  Восток →':'Ортогональная проекция';
}
function render(){
 for(const [id,index] of [['phase',phase],['pose',pose]]){
  [...$(id).children].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)));
 }
 notes();draw();
}
function buttons(id,select){
 [...$(id).children].forEach((b,i)=>b.onclick=()=>{select(i);render()});
}
buttons('phase',i=>{phase=i});
buttons('pose',i=>{
 pose=i;angle=[-.60,0,Math.PI/2,-Math.PI/2,-Math.PI/2][i];
 tilt=[.43,0,0,0,Math.PI/2][i];
});
const canvas=engine.domElement;
canvas.onpointerdown=e=>{
 if(pose)return;
 canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,angle,tilt];
};
canvas.onpointermove=e=>{
 if(!drag||pose)return;
 angle=drag[2]+(drag[0]-e.clientX)*.009;
 tilt=Math.max(0,Math.min(1.47,drag[3]+(e.clientY-drag[1])*.008));draw();
};
canvas.onlostpointercapture=()=>{drag=null};
$('source').href=now.source;
for(const [id,caption] of Object.entries({landscape:'Участок',plan:'Старый план','add-plan':'Новый план','add-facades':'Виды','add-section':'Разрез'})){
 const a=document.createElement('a');a.textContent=caption;a.href=now.links[id];a.target='_blank';a.rel='noopener';
 if($('links').children.length)$('links').append(' · ');
 $('links').append(a);
}
render();new ResizeObserver(draw).observe(root);
