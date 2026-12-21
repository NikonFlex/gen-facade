import {neighbourFacades} from './neighbours.mjs';
import {surface,retaining,pathTriangles,contours} from './yardGrading.mjs';
import {level,terrainProfile,stairway} from './yardTerrain.mjs';
import {renderPlants} from './yardGarden.mjs';
import {renderCar,renderRetreat} from './yardObjects.mjs';

function plantingBed(base,root,[x,z,u,v],style){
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
function yardScene(home,{ring,zones,items,beds=[],route,terrain},style,raw=false){
 const base=-home.c.base;
 const root=new T.Group(),sign=terrain?.sign??0;
 surface(T,root,base,ring,style,sign,raw);
 for(const volume of home.metrics.neighbours?.volumes??[]){
  const mark=solid(T,root,"#536777");
  for(const {center,size} of neighbourFacades(volume)){
   const panel=mark(center,size);
   panel.castShadow=false;panel.name="neighbour-facade";panel.userData.neighbour=volume.id;
  }
 }
 if(raw){
  contours(ring,sign,base,color=>solid(T,root,color));
  return root;
 }
 const stairs=terrain?retaining(ring,route,sign,base,color=>solid(T,root,color)):null;
 yardFence(root,base,{ring,zones,sign});
 if(route){
  const triangles=pathTriangles(route,sign,base,stairs);
  const path=new T.Mesh(geometry(T,triangles),new T.MeshStandardMaterial({color:style.path,side:T.DoubleSide}));
  path.receiveShadow=true;root.add(path);
 }
 yardZones(root,base,{zones,sign,terrain,style},home);
 yardPlants(root,home,style,{items,beds,sign,base});
 return root;
}
function yardFence(root,base,{ring,zones,sign}){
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
}
function yardZones(root,base,{zones,sign,terrain,style},home){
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
}
function yardPlants(root,home,style,{items,beds,sign,base}){
 const layers=new Map();
 function layer(z){
  const h=level(z,sign);
  if(!layers.has(h)){
   const group=new T.Group();group.position.y=h;root.add(group);layers.set(h,group);
  }
  return layers.get(h);
 }
 for(const bed of beds)plantingBed(base,layer(bed[1]),bed,style);
 for(const item of items)layer(item.z);
 for(const [h,group] of layers)renderPlants(T,group,home,style,items.filter(t=>level(t.z,sign)===h));
}
function gradeSection(plan,name){
 const {sign,cut,fill}=plan.terrain;
 const {origin,wall}=terrainProfile;
 const end=Math.min(...plan.ring.map(p=>p[1]));
 const px=z=>40+490*(origin-z)/(origin-end);
 const py=h=>94-h*26;
 const garden=level(end,sign),slope=level(end,sign,true);
 const amounts='Выемка '+cut.toFixed(1)+' м³ · насыпь '+fill.toFixed(1)+' м³';
 const html=`<h3>Продольный профиль · ${name}</h3>
 <svg viewBox="0 0 570 200" role="img" aria-label="Исходный склон пунктиром, проектная поверхность сплошной линией">
 <path d="M40 94 H530" stroke="#cbcabe"/>
 <path d="M40 94 L530 ${py(slope)}" stroke="#a16135" stroke-width="3" stroke-dasharray="6 4"/>
 <path d="M40 94 H${px(wall)} V${py(garden)} H530" fill="none" stroke="#23644f" stroke-width="4"/>
 <g font-size="15" fill="#233831"><text x="8" y="115">Дом</text>
 <text x="115" y="${py(garden)-sign*18+5}">Терраса ${sign>0?'+':''}${garden.toFixed(2)} м</text>
 <text x="530" y="${py(slope)+(sign>0?-7:18)}" text-anchor="end" fill="#934d27">${slope.toFixed(2)} м</text>
 <text x="530" y="198" text-anchor="end">От начала склона ${origin-end} м</text></g></svg>
 <p>Пунктир — исходный склон. Зелёная линия — проект. Высоты показаны в отдельном масштабе. Профиль доведён до самой дальней отметки плана по глубине.</p><strong>${amounts}</strong>`;
 return {html,amounts};
}
