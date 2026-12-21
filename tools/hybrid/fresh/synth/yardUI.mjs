import {compareYards,chooseYard} from './yardChoice.mjs';
import {layout as arrange,yardModes,plots,styles,houseInput} from './yard.mjs';
import {surface,retaining,pathTriangles,contours} from './yardGrading.mjs';
import {level,terrainProfile,stairway} from './yardTerrain.mjs';
import {renderPlants} from './yardGarden.mjs';
import {renderCar,renderRetreat} from './yardObjects.mjs';

import {project24,projectLink,setupProject} from './project24.mjs';
import {recommendGarden} from './garden24.mjs';
const query=new URLSearchParams(location.search);
const project=lib.houses&&project24(lib.houses,query);
const card=project&&lib.houses.find(c=>c.id===project.house);
const $=id=>document.getElementById(id),canvas=document.querySelector('canvas');
const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,250);
const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
Object.assign(renderer.shadowMap,{enabled:true,type:T.PCFSoftShadowMap});
const sun=new T.DirectionalLight(0xffefd7,2.1);
sun.position.set(-16,29,14);
sun.castShadow=true;
Object.assign(sun.shadow.camera,{left:-34,right:34,top:34,bottom:-34,far:90});
sun.shadow.mapSize.set(2048,2048);sun.shadow.normalBias=.018;
scene.add(new T.HemisphereLight(0xffffff,0xd1dad0,1.8),sun);
const home=generate(lib,card?.input??houseInput),building=await model(T,home,{ground:false});
scene.add(building);
const base=-home.c.base;
function plantingBed(root,[x,z,u,v],style){
 const w=u-x,d=v-z,cx=(x+u)/2,cz=(z+v)/2;
 if(!style.soft){
  solid(T,root,style.deck)([cx,base+.009,cz],[w,.018,d]);
  solid(T,root,style.mulch)([cx,base+.022,cz],[w-.11,.01,d-.11]);
  return;
 }
 // Overlapping patches follow the planting strip and soften its ends.
 const horizontal=w>d;
 const width=Math.min(w,d),length=Math.max(w,d);
 const count=Math.ceil(length/width*2);
 for(let i=0;i<count;i++){
  const t=(i/(count-1)-.5)*(length-width);
  const offset=.07*Math.sin(i*2);
  const patch=new T.Mesh(new T.CylinderGeometry(.5,.5,.01,12),new T.MeshStandardMaterial({color:style.mulch}));
  patch.position.set(cx+(horizontal?t:offset),base+.006+i*.0006,cz+(horizontal?offset:t));
  patch.scale.set(width-.15,1,width-.15);patch.receiveShadow=true;root.add(patch);
 }
}
function yardScene({ring,zones,items,beds=[],route,terrain},style){
 const root=new T.Group(),sign=terrain?.sign??0;
 surface(T,root,base,ring,style,sign,raw);
 if(raw){
  contours(ring,sign,base,color=>solid(T,root,color));
  return root;
 }
 const stairs=terrain?retaining(ring,route,sign,base,color=>solid(T,root,color)):null;
 const rail=solid(T,root,'#615749');
 function fence([x,z],[a,b]){
  const wall=terrainProfile.wall;
  if(sign&&(z-wall)*(b-wall)<0){
   const mid=[x+(a-x)*(wall-z)/(b-z),wall];
   fence([x,z],mid);fence(mid,[a,b]);return;
  }
  const y=base+level((z+b)/2,sign);
  const length=Math.hypot(a-x,b-z),angle=Math.atan2(z-b,a-x);
  for(const height of [.25,.61])rail([(x+a)/2,y+height,(z+b)/2],[length,.09,.07],angle);
  const count=Math.ceil(length/2.5);
  for(let n=0;n<=count;n++)rail([x+(a-x)*n/count,y+.38,z+(b-z)*n/count],[.11,.76,.11]);
 }
 for(let n=1;n<ring.length;n++)fence(ring[n],ring[(n+1)%ring.length]);
 const [left,,right]=zones.parking;
 const gate=(zones.entry[0]+zones.entry[2])/2,gap=houseInput.site.gateWidth/2+.05;
 const gaps=[[left,right],[gate-gap,gate+gap]].sort((a,b)=>a[0]-b[0]);
 fence(ring[0],[gaps[0][0],9]);
 fence([gaps[0][1],9],[gaps[1][0],9]);
 fence([gaps[1][1],9],ring[1]);
 if(route){
  const triangles=pathTriangles(route,sign,base,stairs);
  const path=new T.Mesh(geometry(T,triangles),new T.MeshStandardMaterial({color:style.path,side:T.DoubleSide}));
  path.receiveShadow=true;root.add(path);
 }
 for(const [key,[x,z,a,b]] of Object.entries(zones)){
  if(key==='house'||key==='porch'||key==='entry'&&home.metrics.approach)continue;
  const deck=key==='retreat',y=deck&&!terrain ? .12 : .012;
  const ground=base+level((z+b)/2,sign);
  solid(T,root,deck?style.deck:style.path)([(x+a)/2,ground+y/2,(z+b)/2],[a-x,y,b-z]);
  if(deck||key==='parking'){
   const mount=new T.Group();
   mount.position.set((x+a)/2,ground+y,(z+b)/2);root.add(mount);
   if(deck)renderRetreat(T,mount,style);
   else renderCar(T,mount);
  }
 }
 const layers=new Map();
 function layer(z){
  const h=level(z,sign);
  if(!layers.has(h)){
   const group=new T.Group();group.position.y=h;root.add(group);layers.set(h,group);
  }
  return layers.get(h);
 }
 for(const bed of beds)plantingBed(layer(bed[1]),bed,style);
 for(const item of items)layer(item.z);
 for(const [h,group] of layers)renderPlants(T,group,home,style,items.filter(t=>level(t.z,sign)===h));
 return root;
}
let yard,plan,angle=.52,pitch=.8,zoom=1,drag,view='front';
const target=new T.Vector3();
function draw(){
 const w=canvas.clientWidth,h=canvas.clientHeight;
 if(!w||!h||!yard)return;
 renderer.setSize(w,h,false);
 const bounds=new T.Box3().setFromObject(building);
 bounds.getCenter(target);
 if(!raw&&view==='flight'&&plan.terrain){
  const flight=stairway(plan.route,plan.terrain.sign);
  target.set(flight.x,base+.5*plan.terrain.sign,terrainProfile.wall).add(building.position);
 }else if(!raw&&view==='back'){
  const [x,z,u,v]=plan.zones.retreat;
  target.set((x+u)/2,1+level(z,plan.terrain?.sign??0),(z+v)/2).add(building.position);
 }
 const yaw=view==='flight'&&!raw?angle*(target.x>0?1:-1)*(plan.terrain.sign>0?1:-1)+(plan.terrain.sign<0?Math.PI:0):angle;
 camera.position.set(Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),Math.cos(yaw)*Math.cos(pitch)).multiplyScalar(95).add(target);
 camera.lookAt(target);camera.updateMatrixWorld();
 const ext=new T.Vector3();
 for(const [x,z] of plan.ring)for(const y of [base,3]){
  const p=new T.Vector3(x,y,z).add(building.position).applyMatrix4(camera.matrixWorldInverse);
  ext.x=Math.max(ext.x,Math.abs(p.x));ext.y=Math.max(ext.y,Math.abs(p.y));
 }
 const bar=document.querySelector('nav');
 const visible=Math.max(.48,1-2*(bar.offsetTop+bar.offsetHeight+6)/h);
 const half=(!raw&&view==='flight'?Math.max(3.55/visible,4.4*h/w):!raw&&view==='back'?Math.max(7,8*h/w):Math.max(ext.y/visible,ext.x*h/w*1.08))/zoom;
 Object.assign(camera,{top:half,bottom:-half,left:-half*w/h,right:half*w/h});
 camera.updateProjectionMatrix();renderer.render(scene,camera);
}
function setView(id){
 if(raw&&id==='flight'){raw=false;select($('plots').selectedIndex,currentStyle)}
 view=id;zoom=1;
 if(project&&yard){project.view=view;history.replaceState(null,'',projectLink(project))}
 [angle,pitch]={front:[.52,.8],back:[3.58,.86],top:[0,Math.PI/2-.0001],flight:[.68,.56]}[id];
 for(const k of ['front','back','top','flight'])$(k).classList.toggle('active',k===id);
 draw();
}
for(const k of ['front','back','top','flight'])$(k).onclick=()=>setView(k);
function magnify(f){zoom=Math.min(4,Math.max(.5,zoom*f));draw()}
$('plus').onclick=()=>magnify(1.25);$('minus').onclick=()=>magnify(.8);
canvas.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.001))};
canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,angle,pitch]};
canvas.onlostpointercapture=()=>drag=null;
canvas.onpointermove=e=>{
 if(!drag)return;
 angle=drag[2]-(e.clientX-drag[0])*.009;
 pitch=Math.min(1.5707,Math.max(.12,drag[3]+(e.clientY-drag[1])*.007));draw();
};
function describeGrade(){
 const {sign,cut,fill}=plan.terrain;
 const {origin,wall}=terrainProfile;
 const end=Math.min(...plan.ring.map(p=>p[1]));
 const px=z=>40+490*(origin-z)/(origin-end);
 const py=h=>94-h*26;
 const garden=level(end,sign),slope=level(end,sign,true);
 const amounts='Выемка '+cut.toFixed(1)+' м³ · насыпь '+fill.toFixed(1)+' м³';
 $('stats').textContent=raw?'Исходный склон '+(sign>0?'+':'−')+'10% · шаг 0,25 м':amounts;
 $('desc').textContent='Условный склон '+(sign>0?'+':'−')+'10%. Оценка по двум поверхностям. Устойчивость и сток не рассчитаны.';
 $('section').innerHTML=`<h3>Продольный профиль · ${plots[$('plots').selectedIndex].name}</h3>
 <svg viewBox="0 0 570 200" role="img" aria-label="Исходный склон пунктиром, проектная поверхность сплошной линией">
 <path d="M40 94 H530" stroke="#cbcabe"/>
 <path d="M40 94 L530 ${py(slope)}" stroke="#a16135" stroke-width="3" stroke-dasharray="6 4"/>
 <path d="M40 94 H${px(wall)} V${py(garden)} H530" fill="none" stroke="#23644f" stroke-width="4"/>
 <g font-size="15" fill="#233831"><text x="8" y="115">Дом</text>
 <text x="115" y="${py(garden)-sign*18+5}">Терраса ${sign>0?'+':''}${garden.toFixed(2)} м</text>
 <text x="530" y="${py(slope)+(sign>0?-7:18)}" text-anchor="end" fill="#934d27">${slope.toFixed(2)} м</text>
 <text x="530" y="198" text-anchor="end">От начала склона ${origin-end} м</text></g></svg>
 <p>Пунктир — исходный склон. Зелёная линия — проект. Высоты показаны в отдельном масштабе. Профиль доведён до самой дальней отметки плана по глубине.</p><strong>${amounts}</strong>`;
}

let currentStyle=0,mode='terrain',sign=query.get('grade')==='down'?-1:1,raw=query.has('slope');
$('basis').onclick=()=>$('evidence').showModal();
for(const id of ['up','down','raw'])$(id).onclick=()=>{
 if(id==='raw'){raw=!raw;zoom=1}
 else{sign=id==='up'?1:-1;raw=false}
 select($('plots').selectedIndex,currentStyle);
};

if(query.get('surface')==='flat'){mode='adaptive';raw=false}
if([...$('priority').options].some(o=>!o.disabled&&o.value===query.get('priority')))$('priority').value=query.get('priority');
let cachedKey,rows,automatic=$('priority').value;
$('compare').onclick=()=>$('comparison').showModal();
for(const id of ['priority','season','bearing'])$(id).onchange=()=>select($('plots').selectedIndex,currentStyle);
function chosenPlan(p,i,index){
 const style=styles[i];
 $('chooser').hidden=raw||!['terrain','adaptive'].includes(mode);
 if($('chooser').hidden)return arrange(plots[p],style,{mode,sign});
 const config={sign:mode==='terrain'?sign:0,front:+$('bearing').value,day:+$('season').value};
 const key=JSON.stringify([p,i,config]);
 if(key!==cachedKey){
  rows=compareYards(home,plots[p],style,config);
  cachedKey=key;
 }

 if(!rows.length)throw Error('На выбранном участке нет места для прохода и площадки');
 if(!rows[index])index=undefined;
 if($('priority').value!=='manual')automatic=$('priority').value;
 $('priority').value=index===undefined?automatic:'manual';
 const priority=automatic;
 if(project)project.row=index;
 const selected=index===undefined?(priority==='base'?rows[0]:chooseYard(rows,priority)):rows[index];
 const number=rows.indexOf(selected)+1;
 const fmt=n=>n.toFixed(1).replace('.',',');
 const values=r=>[fmt(r.path)+' м',...[r.street,r.sun,r.view].map(n=>fmt(n)+'%')];
 const [path,street,light,view]=values(selected);
 const reason=index===undefined?$('priority').selectedOptions[0].textContent:'Ручной просмотр';
 $('explain').textContent=reason+' · №'+number+' из '+rows.length+' · ступеней в саду '+selected.steps;
 $('result').textContent=(index===undefined?'':'Просмотр ')+
  '№'+number+'/'+rows.length+' · '+path+' · '+selected.steps+' ступ. · улица '+street+' · солнце '+light+' · окна '+view;
 $('options').replaceChildren();
 rows.forEach((row,j)=>{
  const tr=$('options').insertRow();
  if(row===selected)tr.className='selected';
  const btn=document.createElement('button');
  btn.textContent=(j+1)+' · '+(row.plan.route[0][0]===row.plan.zones.entry[0]?'слева':'справа');
  btn.onclick=()=>{$('comparison').close();select(p,i,j)};
  tr.insertCell().append(btn);
  for(const value of values(row))tr.insertCell().textContent=value;
 });
 return selected.plan;
}

function select(p,i,index){
 const style=styles[i];
 if(project){
  currentStyle=i;
  $('plots').selectedIndex=p;
  Object.assign(project,{plot:p,grade:mode==='terrain'?sign:0,day:+$('season').value,front:+$('bearing').value,
   priority:$('priority').value==='manual'?automatic:$('priority').value,view,row:index});
  history.replaceState(null,'',projectLink(project));
 }
 try{
  plan=chosenPlan(p,i,index);
 }catch(error){
  if(!project)throw error;
  canvas.style.visibility='hidden';
  $('alert').hidden=false;
  $('alert').textContent=error.message+'. Измените участок, сад или рельеф.';
  $('compare').disabled=true;
  $('result').textContent=$('stats').textContent=$('num').textContent=$('section').textContent='';
  return;
 }
 canvas.style.visibility='visible';
 $('alert').hidden=true;
 $('compare').disabled=false;
 const next=yardScene(plan,style);
 if(yard){
  building.remove(yard);
  release(yard);
 }
 building.getObjectByName('site-path')?.material.color.set(style.path);
 yard=next;building.add(yard);
 currentStyle=i;$('plots').selectedIndex=p;
 [...$('styles').children].forEach((btn,j)=>btn.classList.toggle('active',j===i));
 if($('styles').scrollWidth>$('styles').clientWidth)$('styles').children[i].scrollIntoView({block:'nearest',inline:'center'});
 for(const id of yardModes){
  const active=mode===id;
  $(id).classList.toggle('active',active);
  $(id).setAttribute('aria-pressed',String(active));
 }
 $('stats').textContent=Math.round(plan.area)+' м² · '+plan.items.length+' объектов сада';
 if(plan.route){
  const metres=plan.route.slice(1).reduce((sum,[x,z],i)=>sum+Math.hypot(x-plan.route[i][0],z-plan.route[i][1]),0);
  const side=plan.route[0][0]===plan.zones.entry[0]?'слева':'справа';
  const position=plan.zones.retreat[3]<plan.zones.house[1]?'за домом':'сбоку от дома';
  $('stats').textContent=Math.round(plan.area)+' м² · от развилки '+metres.toFixed(1)+' м';
  $('desc').textContent=style.description+'. Площадка '+position+'. Дорожка '+side+'.';
 }else $('desc').textContent=mode==='before'?'Исходная расстановка по свободным местам.':style.description+'. '+style.intent;
 $('grades').hidden=!plan.terrain;
 $('section').innerHTML='';
 if(plan.terrain)describeGrade();
 $('up').classList.toggle('active',sign>0);
 $('down').classList.toggle('active',sign<0);
 $('raw').textContent=raw?'Проект':'Склон';
 $('raw').classList.toggle('active',raw);
 $('flight').classList.toggle('active',!raw&&view==='flight');
 $('num').textContent=(p*styles.length+i+1)+' / '+plots.length*styles.length;
 history.replaceState(null,'',project?projectLink(project):'#'+(p*styles.length+i+1));
 draw();
}
for(const p of plots)$('plots').add(new Option(p.name));
$('plots').onchange=()=>select($('plots').selectedIndex,currentStyle);
styles.forEach((s,i)=>{
 const b=document.createElement('button');
 b.innerHTML='<i style="background:'+s.accent+'"></i>'+s.name;
 b.onclick=()=>select($('plots').selectedIndex,i);$('styles').append(b);
});
for(const id of yardModes)$(id).onclick=()=>{
 mode=id;raw=false;
 if(view==='flight'&&mode!=='terrain')setView('front');
 select($('plots').selectedIndex,currentStyle);
};
function jump(n){select(Math.floor(n/styles.length),n%styles.length)}
$('next').onclick=()=>jump(($('plots').selectedIndex*styles.length+currentStyle+1)%(plots.length*styles.length));
const start=Number(location.hash.slice(1))-1;
const initialView=query.get('view');
if(project){
 const rec=recommendGarden(card.style);
 function showSheets(){
  const sheets=$('sheets');
  sheets.replaceChildren();
  if(card.reason)sheets.textContent=card.reason;
  for(const w of home.walls){
   const image=new Image(),label=document.createElement('h3');
   label.textContent='Стена '+(w.index+1)+(w.index?'':' · вход')+' · '+w.length.toFixed(2)+' м';
   image.alt=label.textContent;
   image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(elevation21(home,w));
   sheets.append(label,image);
  }
  $('drawings').showModal();
 }
 setupProject($,lib.houses,lib.plans,project,card,{
  recommended:rec.index,
  house:(house,plot)=>location.search=projectLink({...project,house,plot,row:undefined})
 },showSheets);
 function updateProject(row){
  project.garden=$('garden').value;
  sign=+$('slope').value;
  mode=sign?'terrain':'adaptive';raw=false;
  const auto=project.garden==='auto';
  const i=auto?rec.index:+project.garden;
  $('suggestion').textContent=auto?rec.reason:styles[i].description;
  select(project.plot,i,row);
 }
 $('garden').onchange=$('slope').onchange=()=>updateProject();
 setView(['back','top'].includes(project.view)?project.view:'front');
 updateProject(project.row);
}else{
 setView(['back','top','flight'].includes(initialView)?initialView:'front');jump(Number.isInteger(start)&&start>=0&&start<plots.length*styles.length?start:0);
}
new ResizeObserver(draw).observe(canvas);
