import {cutWindows} from './openings28.mjs';
import {upperPlan,upperPlanes,joinStoreys,plans26} from './storeys26.mjs';
import {checkRoofForm,prepareRoofForm,roofFaces,roofGroups,compound27} from './roof27.mjs';
import {roofMap21,roofTile,swatch21,lamp21,modes21} from './appearance21.mjs';
import {roofVariant21,specialPlanes21,decorate,resolvePlatforms,renderDecor21,available21} from './decor21.mjs';
export {available21};
export {pin21} from './decor21.mjs';
import {restyle,styleDiff} from './restyle.mjs';
import {proportions} from './proportions.mjs';
import {activity} from './activity.mjs';
import {balance} from './balance.mjs';
import {streetRooms} from './streetRooms.mjs';
import {bayPlan,projectionImage,projection,peakHeight as peak} from './projection.mjs';
import {pediment} from './pediment.mjs';
import {lockRidge} from './ridge-lock.mjs';
import {wingLinks} from './wing-links.mjs';
import {neighbours} from './neighbours.mjs';
import {recessPlan,recesses,recessImage} from './recesses.mjs';
import {daylightStudy,fitCover} from './daylight.mjs';
import {prepareTrim,fitTrim} from './casing.mjs';
import {boundaries,boundaryImage} from './boundaries.mjs';
import {screenReport} from './screens.mjs';
import {views,viewImage} from './views.mjs';
import {schedule,sashMarks} from './operable.mjs';
import {plotImage,plotEdges,groundBounds} from './orientation.mjs';
import {joinImage,sightImage,partitionFaces,pointInPlan} from './sightlines.mjs';
import {connectivity,projected} from './veranda.mjs';
import {shadeStudy,shadeImage,finishBoxes} from './shade.mjs';
import {approachImage,stairSpec,approach} from './approach.mjs';
import {fitRoof,roofImage,gablePlanes,section,projectRoof} from './roofview.mjs';
import {lineImage,study,labels as lineLabels} from './linework.mjs';
import {finishes} from './finishes.mjs';
import {prepareDecks,validateAccess,deckMetrics,otherPlatforms} from './decks.mjs';
// Plan coordinates are metres right and back from the street. Heights are relative to floor 1.
import {describe} from './composition.mjs';
import {Constraint,compose} from './openings.mjs';
import {attach,blocked,wallBase} from './wings.mjs';
import {detailSpec,detailReport,validateDetails,defaultDetail,openingCeiling} from './details.mjs';
export {Constraint};
function check(ok,message){if(!ok)throw new Constraint(message)}
const finite=Number.isFinite,eps=1e-8;
const norm=([x,y])=>Math.hypot(x,y);
const delta=([x,y],[a,b])=>[x-a,y-b];
const cross=([x,y],[u,v])=>x*v-y*u;
const turn=(a,b,c)=>cross(delta(b,a),delta(c,a));
const mix=(a,b,f)=>a+(b-a)*f;
const pair=(pts,i)=>[pts[i],pts[(i+1)%pts.length]];
function intersects([a,b],[c,d]){
 const separate=k=>Math.max(a[k],b[k])+eps<Math.min(c[k],d[k]) || Math.max(c[k],d[k])+eps<Math.min(a[k],b[k]);
 return !separate(0)&&!separate(1)&&turn(a,b,c)*turn(a,b,d)<=eps&&turn(c,d,a)*turn(c,d,b)<=eps;
}
function polygon(points,c){
 check(Array.isArray(points)&&points.length>=3&&points.length<=64,'Нужно 3–64 вершины');
 const pts=points.map(p=>{
  check(Array.isArray(p)&&p.length===2&&p.every(v=>finite(v)&&v>=0&&v<=1),'План вне прямоугольника 0…1');
  return [p[0]*c.width,p[1]*c.depth];
 });
 check(pts[0][0]===0&&pts[1][0]===c.width&&pts[0][1]===0&&pts[1][1]===0,'Первое ребро должно идти от [0,0] к [1,0]');
 check(Math.max(...pts.map(p=>p[1]))===c.depth,'План не достигает заданной глубины');
 return validateRing(pts);
}
function validateRing(pts){
 const n=pts.length;
 for(let i=0;i<n;i++){
  const [a,b]=pair(pts,i);
  check(norm(delta(a,b))>=.5&&Math.abs(turn(a,b,pts[(i+2)%n]))>eps,'Короткое ребро или вырожденный угол');
  for(let j=i+2;j<n;j++){
   if(i===0&&j===n-1)continue;
   check(!intersects([a,b],pair(pts,j)),'Контур пересекает себя');
  }
 }
 return pts;
}
function options(lib,input){
 check(input&&typeof input==='object'&&!Array.isArray(input),'Ожидается объект настроек');
 for(const k of Object.keys(input))check(k==='upper'||k==='decor'||k==='gableForm'||Object.hasOwn(lib.defaults,k),'Неизвестный параметр '+k);
 const c={...lib.defaults,...input};
 checkRoofForm(c);
 if(c.decor===null)delete c.decor;
 check(c.colors&&typeof c.colors==='object'&&!Array.isArray(c.colors),'Нужен словарь цветов');
 for(const [k,v] of Object.entries(c.colors)){
  check(['main','roof','trim','accent','door','glass','plinth'].includes(k)&&typeof v==='string'&&/^#[a-f0-9]{6}$/i.test(v),'Ожидается роль и цвет #RRGGBB');
 }
 for(const [k,[a,b]] of Object.entries(lib.limits))check(finite(c[k])&&c[k]>=a&&c[k]<=b,k+' вне диапазона '+a+'…'+b);
 for(const k of ['floors','seed','theme'])check(Number.isInteger(c[k])&&c[k]>=0,'Нужно целое значение '+k);
 for(const k of ['plan','profile','roof','deck'])check(typeof c[k]==='string'&&Object.hasOwn(lib[k+'s'],c[k]),'Нет варианта '+k);
 check(typeof c.material==='string'&&/^[a-z0-9_]+$/.test(c.material),'Неверное покрытие');
 check(c.floors>=2||!['both','balcony'].includes(c.deck),'Для балкона нужен второй этаж');
 check(c.deck==='none'||c.span<=c.width-.8,'Площадка шире доступной стены');
 check(!c.fold||c.roof==='gable','Излом только у двускатной крыши');
 const reach=Math.min(c.entryAt,1-c.entryAt)*c.width;
 check(reach>=(c.deck==='none'?1:c.span/2)+.4-eps,'У края стены не помещается площадка');
 check(c.composition!=='legacy'||c.entryAt===.5||c.fixed!==null,'Для исходной сетки оставьте вход в центре');
 check(c.base+Math.min(0,c.depth*c.grade/100)>=.12-eps,'Земля выше цоколя. Поднимите основание или уменьшите встречный уклон');
 if(lib.materials)check(Object.hasOwn(lib.materials,c.material)&&lib.themes[c.theme],'Нет такой темы или покрытия');
 return c;
}
export function roofAt(source,x,y){
 if(Array.isArray(source))return Math.min(...source.map(([a,b,d])=>a*x+b*y+d));
 if(source.interface26){
  const [lower,upper]=source.storeys;
  // pointInPlan returns null on the boundary, which belongs to the roof.
  if(pointInPlan(upper.pts,[x,y])===false)
   return pointInPlan(lower.pts,[x,y])===false?null:source.c.level;
 }
 return Math.max(...roofGroups(source).map(planes=>roofAt(planes,x,y)));
}
// Plan depth is -Z in Three. Intersect each triangle separately to preserve concavities.
function clip(vertices,dist){
 const kept=[];
 for(let i=0;i<vertices.length;i++){
  const [a,b]=pair(vertices,i),u=dist(a),v=dist(b);
  if(u<=0)kept.push(a);
  if(u*v<0)kept.push(a.map((x,j)=>mix(x,b[j],u/(u-v))));
 }
 return kept;
}

function roofPlanes(pts,c,h){
 if(c.gableForm==='compound')return compound27(pts,c,h);
 const {width:w,depth:d,rise:r}=c;
 if(c.roof==='flat')return [[0,0,h]];
 if(c.roof==='shed')return [[0,r/d,h]];
 if(c.roof==='gable'){
  const shape=roofVariant21(c)===122?{...c,fold:c.fold||.6}:c;
  return specialPlanes21(c,h,gablePlanes(shape,h));
 }
 // Hip planes from perimeter edges are valid only on convex footprints.
 check(c.roof==='hip','Неизвестная конструкция');
 const planes=pts.map((p,i)=>{
  const [,q]=pair(pts,i),v=delta(q,p),L=norm(v);
  check(pts.every(t=>turn(p,q,t)>=-eps),'Вальмовая крыша требует выпуклого плана');
  return [-v[1]/L,v[0]/L,cross(v,p)*-1/L];
 });
 const height=peak(planes,pts);
 check(height>eps,'Вырожденная вальма');
 return planes.map(([a,b,e])=>[a*r/height,b*r/height,h+e*r/height]);
}
function profile(planes,w,folded=false){
 const {start:a,end:b,length:L}=w,values=[0,1];
 for(let i=0;i<planes.length;i++)for(let j=0;j<i;j++){
  const diff=p=>roofAt([planes[i]],...p)-roofAt([planes[j]],...p);
  const t=diff(a)/(diff(a)-diff(b));
  if(t>eps&&t<1-eps){
   const p=a.map((x,k)=>mix(x,b[k],t));
   if(!folded||roofAt([planes[i]],...p)<=roofAt(planes,...p)+eps)values.push(t);
  }
 }
 return values.sort((u,v)=>u-v).filter((t,i,ts)=>!i||t-ts[i-1]>(folded?eps:0)).map(t=>[L*t,roofAt(planes,...(t===1?b:a.map((x,i)=>mix(x,b[i],t))))]);
}
function clearance(pts,i,r){
 const v=delta(pts[(i+pts.length-1)%pts.length],pts[i]),u=delta(pair(pts,i)[1],pts[i]);
 return Math.max(r.corner,r.thickness*(norm(v)*norm(u)+v[0]*u[0]+v[1]*u[1])/Math.abs(cross(u,v)));
}
function layout(h,w,rng){
 const {c,r,style}=h,{length:L,margins:[l,m]}=w;
 const count=Math.min(Math.floor(L/1.85),Math.floor(L/c.pitch+rng()*.75));
 const front=w.index===0,n=front?Math.max(1,2*Math.floor((count-1)/2)+1):count;
 const spacing=L/n,width=Math.min(style.width*(.84+.3*rng()),spacing-r.pier,spacing-2*Math.max(l,m));
 const row=[];
 for(let f=(w.floor??1)-1;f<(w.floors??c.floors);f++)for(let i=0;i<n;i++){
  const central=front&&i===(n-1)/2;
  const door=central&&(f===0||(f===1&&h.balcony));
  if(!door&&width<.55)continue;
  const u=(i+.5)*spacing,base=f*c.level;
  row.push({u,width:door?r.door:width,b:base+(door?0:style.sill),t:base+(door?r.doorTop:style.head),
   panes:door?1:style.panes,kind:door?(f?'exit':'entry'):'window'});
 }
 return row;
}
// All edges intersecting the outward clearance strip, including partial overlaps.
function clearStrip(h,w,o,gap=h.r.roofGap){
 const [dx,dz]=delta(w.end,w.start),L=w.length;
 const local=p=>{
  const [x,z]=delta(p,w.start);
  return [(x*dx+z*dz)/L-o.u,(x*dz-z*dx)/L];
 };
 for(const b of h.blocks){
  if(b.id===w.block||b.id===w.join?.id)continue;
  let section=b.pts;
  for(const distance of [([u])=>u-o.width/2,([u])=>-u-o.width/2,([,v])=>-v,([,v])=>v-h.r.clearance]){
   section=clip(section,p=>distance(local(p)));
  }
  if(section.length&&peak(b.planes,section)+gap>o.b+eps)return false;
 }
 for(const other of h.walls){
  if(other===w||other.block||other.floor&&other.floor!==Math.floor(o.b/h.c.level)+1)continue;
  const [a,b]=[other.start,other.end].map(local),v=b[0]-a[0];
  const half=o.width/2;
  if(Math.abs(v)<eps){
   if(Math.abs(a[0])>half)continue;
   if(Math.max(a[1],b[1])>eps&&Math.min(a[1],b[1])<h.r.clearance-eps)return false;
  }else{
   const limits=[(-half-a[0])/v,(half-a[0])/v];
   const lo=Math.max(0,Math.min(...limits)),hi=Math.min(1,Math.max(...limits));
   if(lo>hi)continue;
   const y=[lo,hi].map(t=>mix(a[1],b[1],t));
   if(Math.max(...y)>eps&&Math.min(...y)<h.r.clearance-eps)return false;
  }
 }
 return true;
}
function validateRow(h,w){
 const {c,r}=h;
 check(Array.isArray(w.openings)&&w.openings.length<=100,'Неверный массив проёмов');
 for(const [i,o] of w.openings.entries()){
  check(o&&[o.u,o.width,o.b,o.t].every(finite)&&o.width>=.4&&o.b>=0&&o.t-o.b>=.4-eps,'Размеры проёма');
  check(Number.isInteger(o.panes)&&o.panes>0&&o.panes<=8&&o.width/o.panes>.12,'Переплёт');
  const f=Math.floor(o.b/c.level),base=f*c.level;
  check(!w.floor||w.floor===f+1,"Проём вне этажа стены");
  check(f<(w.floors??c.floors)&&o.t<=openingCeiling(h,w,o)-r.lintel,'Проём пересекает перекрытие или карниз');
  check(o.u-o.width/2>=w.margins[0]-eps&&o.u+o.width/2<=w.length-w.margins[1]+eps,'Отступ от угла');
  const span=blocked(w,o.b,r.corner,r.roofGap);
  check(!span||o.u+o.width/2<=span[0]+eps||o.u-o.width/2>=span[1]-eps,'Окно пересекает примыкание крыла');
  check(clearStrip(h,w,o),'Малый зазор перед проёмом');
  if(o.kind==='window')check(o.b>=base+.12,'Низ окна');
  else{
   check(o.panes===1,'У двери одна створка');

  }
  for(const p of w.openings.slice(0,i)){
   const gap=Math.abs(p.u-o.u)-(p.width+o.width)/2;
   if((p.kind==="entry"&&o.kind==="window"&&f===0)||(o.kind==="entry"&&p.kind==="window"&&p.b<c.level))
    check(gap>=c.entryGap-eps,"Окно слишком близко к входу");
   check(gap>=r.pier-eps||o.b>=p.t+r.pier-eps||p.b>=o.t+r.pier-eps,'Слишком узкий простенок');
  }
 }
 validateAccess(h,w);
 validateDetails(h,w,clearStrip);
}
export function generate(lib,input={}){
 check(lib.materials&&lib.themes,'Не собран каталог D39/D40');
 return geometryOnly(lib,input);
}
export function geometryOnly(lib,input={}){
 const c=options(lib,input);
 if(c.lightGoal!==null)return fitCover(lib,c,construct);
 if(c.roofView&&Object.hasOwn(c.roofView,'target'))return fitRoof(lib,c,settings=>construct(lib,settings));
 return construct(lib,c);
}
function appendWalls(h,pts,floor){
 const {c,r,planes,roofVariant}=h;
 for(let i=0;i<pts.length;i++){
  const [start,end]=pair(pts,i),length=norm(delta(end,start));
  const margins=[i,(i+1)%pts.length].map(j=>clearance(pts,j,r));
  const ground=[start,end].map(p=>floor===2?c.level:-c.base-p[1]*c.grade/100);
  const prev=h.walls.at(-1),offset=prev?prev.offset+prev.length:0;
  const w={index:h.walls.length,start,end,length,ground,margins,offset};
  if(floor)Object.assign(w,{floor,floors:floor});
  w.top=floor===1?[[0,c.level],[length,c.level]]:h.roofForm?.tops?.[i]??profile(planes,w,c.fold>0||!!roofVariant);
  h.walls.push(w);
 }
}
function construct(lib,c){
 const r=lib.rules,style=lib.profiles[c.profile];
 const outline=c.bay!==null?bayPlan(c):c.recess!==null?recessPlan(c):c.points===null?lib.plans[c.plan].points:c.points;
 const pts=polygon(outline,c),eaves=c.level*c.floors;
 const upper=c.upper==null?null:upperPlan(c,validateRing);
 const planes=upper?upperPlanes(upper,c,eaves,roofPlanes):roofPlanes(pts,c,eaves);
 const balcony=['both','balcony'].includes(c.deck),terrace=['both','terrace'].includes(c.deck);
 const h={c,r,pts,eaves,planes,style,balcony,terrace,landing:terrace?c.span:2,walls:[]};

 const roofVariant=roofVariant21(c);
 if(roofVariant)h.roofVariant=roofVariant;
 prepareRoofForm(h);
 h.detail=detailSpec(lib,c);
 const trim=c.casingFit===null?null:prepareTrim(lib,h);
 const rng=randomStream(Math.imul(c.seed+1,0x85ebca6b));
 appendWalls(h,pts,upper?1:null);
 attach(h,{roofPlanes,profile});
 if(upper){
  joinStoreys(h);
  appendWalls(h,upper.pts,2);
 }
 prepareDecks(h);
 if(c.fixed!==null)check(Array.isArray(c.fixed)&&c.fixed.length===h.walls.length,'Не совпадает число стен');
 let lock=null;
 if(c.ridgeLock!==null){
  lock=lockRidge(h,lib.limits);
  c=h.c={...c,ridgeAt:lock.ridgeAt};
  h.planes=roofPlanes(pts,c,eaves);
  for(const w of h.walls)if(!w.block)w.top=profile(h.planes,w,c.fold>0);
 }
 const original=randomStream(c.seed);
 compose(h,lib,{rng,validate:validateRow,legacy:(a,w)=>layout(a,w,original)});
 if(trim)fitTrim(h,trim,clearStrip);
 h.metrics.decks=deckMetrics(h);
 h.metrics.projection=projection(h);
 if(c.activity!==null)h.metrics.activity=activity(h,c.activity,lib.layout.uses);
 if(c.plot)h.metrics.streetRooms=Object.fromEntries(Object.keys(c.plot.streets).map(k=>[k,streetRooms(h,k)]));
 if(c.passages!==null||h.decks.some(d=>d.across!==undefined))h.metrics.links=connectivity(h);
 h.metrics.details=detailReport(h);
 if(trim)delete h.localTrim;
 h.metrics.boundaries=boundaries(h);
 h.metrics.recesses=recesses(h);
 if(h.blocks.length)h.metrics.wingLinks=wingLinks(h,c.passageSize);
 neighbours(h);
 if(c.operable!=null)h.metrics.operable=schedule(h);
 h.composition=describe(h);
 h.metrics.pediments=pediment(h);
 if(lock){
  const u=h.composition.walls[lock.wall].gable?.u;
  check(Math.abs(u-lock.u)<eps,'Привязка конька · на стене нет нужного фронтона');
  h.metrics.ridgeLock=lock;
 }
 h.platforms=[...platforms(h),...otherPlatforms(h)];
 if(h.screens.length){
  h.metrics.screens=screenReport(h);
  h.platforms.push(...h.screens.map(s=>s.box));
 }
 if(c.site!==null)h.metrics.approach=approach(h);
 if(c.viewStudy!=null)h.metrics.views=views(h);
 if(lib.materials){
  h.material=lib.materials[c.material];
  h.metrics.finishes=finishes(lib,h);
 }
 check(!c.balanceGoal||lib.materials,'Для подбора центра нужен каталог');
 h.metrics.balance=balance(h);
 h.metrics.roofSection=section(h);
 if(c.roofView!==null)h.metrics.roofView=projectRoof(h,c.roofView);
 if(c.sunStudy!==null)h.metrics.shade=shadeStudy(h);
 if(c.daylight!==null)h.metrics.daylight=daylightStudy(h);
 if(h.metrics.daylight&&h.metrics.neighbours)h.metrics.neighbours.without=daylightStudy(h,false);
 if(c.lineStudy!=null)h.metrics.lines=study(h,c.lineStudy);
 if(Object.hasOwn(c,'decor')){
  h.decor=decorate(h);
  roofTile(h,lib);
  h.platforms=resolvePlatforms(h);
 }
 cutWindows(h);
 return h;
}

// Front appendages use the same boxes in a front projection and in the 3D scene.
export function platforms(h){
 const {c,r,balcony,terrace,landing}=h,x=c.width*c.entryAt,out=[];
 let deck=0;
 const add=(role,center,size)=>out.push({role,center,size,deck});
 const {depth,risers:stepCount,rise:dh}=stairSpec(h);
 add('accent',[x,-r.slab/2,depth/2],[landing,r.slab,depth]);
 for(let i=1;i<stepCount;i++){
  const height=c.base-i*dh;
  add('plinth',[x,-c.base+height/2,depth+(i-.5)*r.tread],[Math.min(landing,2),height,r.tread]);
 }
 for(const s of [-1,1])for(const z of [.12,depth-.12]){
  const ground=-c.base;
  check(ground< -r.slab,'Площадка пересекает склон');
  add('plinth',[x+s*(landing/2-.12),(ground-r.slab)/2,z],[.16,-ground-r.slab,.16]);
 }
 if(balcony){
  deck=1;
  const w=c.span,d=c.projection,y=c.level;
  add('accent',[x,y-r.slab/2,d/2],[w,r.slab,d]);
  add('trim',[x,y+r.rail,d],[w,.07,.07]);
  for(const s of [-1,1])add('trim',[x+s*w/2,y+r.rail,d/2],[.07,.07,d]);
  const post=(u,v)=>add('trim',[u,y+r.rail/2,v],[.042,r.rail,.042]);
  for(let i=0;i<=24;i++)post(x-w/2+w*i/24,d);
  for(const s of [-1,1])for(let i=0;i<8;i++)post(x+s*w/2,d*i/8);
 }
 return out.sort((a,b)=>(a.center[2]+a.size[2]/2)-(b.center[2]+b.size[2]/2));
}
const coords=pts=>pts.map(([x,y])=>x+','+(-y)).join(' ');
const poly=(points,color)=>'<polygon points="'+coords(points)+'" fill="'+color+'"/>';
const rect=(x,y,w,d,color)=>'<rect x="'+x+'" y="'+(-y-d)+'" width="'+w+'" height="'+d+'" fill="'+color+'"/>';
function panes(o,colors,item,sashes){
 const {u,width:w,b,t}=o,x=u-w/2;
 let svg=rect(x,b,w,t-b,o.kind==='entry'?colors.door:colors.glass);
 for(const p of (item??defaultDetail(o)).parts){
  svg+='<g data-detail="'+p.layer+'">'+rect(p.x,p.y,p.width,p.height,colors.trim)+'</g>';
 }
 if(sashes)svg+=sashMarks(item,sashes);
 if(o.kind==='entry')svg+=rect(x+w*.78,b+.88,.045,.53,colors.trim);
 return svg;
}
function wallPattern(h,z){
 const m=z?h.coatings[z.material]:h.material,color=z?z.color:h.colors.main;
 if(!m.svg||h.c.texture===false)return {fill:color,def:''};
 const id='paint-'+(z?z.material:h.c.material)+'-'+color.slice(1);
 const ink='#'+color.slice(1).match(/../g).map(s=>Math.round(parseInt(s,16)*.69).toString(16).padStart(2,'0')).join('');
 const def=m.svg.replace(/id="[^"]+"/,'id="'+id+'"').replace(/#[0-9a-f]{6}/ig,v=>v.toLowerCase()===m.color.toLowerCase()?color:ink);
 return {fill:'url(#'+id+')',def};
}
function patterns(h){
 const zones=h.metrics.finishes?.zones??[];
 return [...new Set([wallPattern(h).def,...zones.map(z=>wallPattern(h,z).def)])].join('');
}
function wallMarkup(h,w,projection){
 const {length:L,top,ground:g,offset}=w,{colors:p}=h;
 const points=[...wallBase(w,false),...top.slice().reverse()];
 const fill=wallPattern(h).fill;
 const patch=(pts,paint)=>poly(pts.map(([x,y])=>[x+offset,y-h.eaves]),paint);
 const zones=h.metrics.finishes?.walls[w.index].zones??[];
 const surface=patch(points,fill)+zones.map(z=>patch(z.points,wallPattern(h,z).fill)).join('');
 const runs=w.join?[[0,w.join.from],[w.join.to,L]]:[[0,L]];
 const ground=u=>mix(g[0],g[1],u/L);
 let body=w.floor===2?'':runs.map(([a,b])=>poly([[a,0],[a,ground(a)],[b,ground(b)],[b,0]],p.plinth)).join('');
 body+='<g transform="translate('+(-offset)+' '+(-h.eaves)+')">'+surface+'</g>';
 const light=h.decor?.effects.windows&&lamp21(h);
 const paints=light?.power?{...p,glass:light.color}:p;
 const replaced=new Set(h.decor?.parts.filter(p=>p.wall===w.index&&p.cut).map(p=>p.opening));
 body+=w.openings.map((o,i)=>replaced.has(i)?'':panes(o,paints,h.metrics.details?.[w.index].items[i],projection&&h.metrics.operable?.walls[w.index][i])).join('');
 if(projection){
  for(const face of roofFaces(h,w))body+='<g data-form="'+h.roofForm.kind+'">'+poly(face,p.roof)+'</g>';
  body+='<polyline points="'+coords(top)+'" fill="none" stroke="'+p.roof+'" stroke-width=".14"/>';
  for(const box of projected(h,w)){
   const [x,y]=box.local??box.center,[a,b]=box.size;
   const color=p[box.role],feet=box.feet?.map(q=>q[1]);
   const mark=feet?poly([[x-a/2,y+b/2],[x-a/2,Math.min(feet[0],feet[1])],
    [x+a/2,Math.min(feet[2],feet[3])],[x+a/2,y+b/2]],color):rect(x-a/2,y-b/2,a,b,color);
   body+='<g data-deck="'+(box.deck??(y>0?1:0))+'">'+mark+'</g>';
  }
 }
 if(projection&&h.decor){
  for(const p of roofMarks(h,w))body+='<g data-gf21-roof="'+h.decor.rooftop.id+'">'+poly(p.points,p.color)+'</g>';
  for(const p of wallParts(h,w)){
   body+='<g data-gf21="'+p.key+'">'+poly(p.points,p.color)+'</g>';
  }
 }
 return body;
}
export function bounds(w){
 const min=Math.min(...w.ground),max=Math.max(...w.top.map(t=>t[1]));
 return {min,max,height:max-min};
}
export function wallImage(h,w){
 const {height,max}=bounds(w),L=w.length,density=Math.min(128,2048/L);
 return '<svg xmlns="http://www.w3.org/2000/svg" width="'+Math.ceil(L*density)+'" height="'+Math.ceil(height*density)+'" viewBox="0 '+(-max)+' '+L+' '+height+'" preserveAspectRatio="none"><defs>'+patterns(h)+'</defs>'+wallMarkup(h,w,false)+'</svg>';
}
function roofMarks(h,w){
 return (h.decor?.rooftop?.projection??[]).filter(p=>p.wall===w.index);
}
function wallParts(h,w){
 return (h.decor?.parts??[]).filter(p=>p.wall===w.index).sort((a,b)=>a.z+a.depth-b.z-b.depth);
}
function drawingBounds(h,w,fragment=false){
 if(!fragment&&!h.decor&&!h.roofForm)return {...bounds(w),left:0,right:w.length};
 const b=bounds(w),pts=[...wallParts(h,w),...roofMarks(h,w)].flatMap(p=>p.points);
 pts.push(...roofFaces(h,w).flat());
 let left=0,right=w.length;
 for(const [u,y] of pts){
  left=Math.min(left,u);right=Math.max(right,u);
  b.max=Math.max(b.max,y);b.min=Math.min(b.min,y);
 }
 for(const box of projected(h,w)){
  const [u,y]=box.local??box.center,[width,height]=box.size;
  left=Math.min(left,u-width/2);right=Math.max(right,u+width/2);
  b.max=Math.max(b.max,y+height/2);
  b.min=Math.min(b.min,y-height/2,...(box.feet??[]).map(q=>q[1]));
 }
 return {...b,left,right};
}
export function elevation21(h,w){
 const {left,right,max,min}=drawingBounds(h,w,true);
 const view=[left-.2,-max-.2,right-left+.4,max-min+.4].join(' ');
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+view+'"><defs>'+patterns(h)+'</defs>'+wallMarkup(h,w,true)+'</svg>';
}
export function sheet(h){
 const width=Math.max(h.interface26?h.extent.width:0,...h.walls.map(w=>{const b=drawingBounds(h,w);return b.right-b.left}))+1;
 let {y,content}=h.interface26?plans26(h):{y:.5,content:''};
 if(h.decor?.tile){content=swatch21(h.decor.tile);y+=1}
 for(const w of h.walls){
  const b=drawingBounds(h,w);
  const title=(w.floor?'Этаж '+w.floor+' · ':'')+(w.block?'Крыло '+w.block+' · ':'')+'Стена '+(w.index+1)+' · '+w.length.toFixed(2)+' м'+(w.index?'':' · вход');
  content+='<text x=".5" y="'+y+'" font-size=".32" font-family="sans-serif">'+title+'</text>';
  y+=b.max+.35;
  content+='<g transform="translate('+(b.left===0?'.5':.5-b.left)+' '+y+')">'+wallMarkup(h,w,true)+'</g>';
  const bottoms=projected(h,w).filter(box=>box.wall!==undefined).flatMap(box=>box.feet?.map(p=>p[1])??[box.center[1]-box.size[1]/2]);
  y+=1-Math.min(b.min,...bottoms);
 }
 return '<svg xmlns="http://www.w3.org/2000/svg" width="'+Math.ceil(width*80)+'" height="'+Math.ceil(y*80)+'" viewBox="0 0 '+width+' '+y+'"><defs>'+patterns(h)+'</defs><rect width="100%" height="100%" fill="white"/>'+content+'</svg>';
}

function randomStream(seed){
 let state=seed;
 return ()=>((state=(Math.imul(state,1664525)+1013904223)>>>0)/4294967296);
}
function sampleSide(lib,c,random){
 const pts=lib.plans[c.plan].points;
 const wall=1+Math.floor(random()*(pts.length-1)),[a,b]=pair(pts,wall);
 const length=Math.hypot((a[0]-b[0])*c.width,(a[1]-b[1])*c.depth);
 return {wall,length};
}
// A sample is repeatable by its seed, independently of previous successes and rejections.
export function sample(lib,seed){
 const random=randomStream(Math.imul(seed+1,0x9e3779b1));
 const pick=list=>list[Math.floor(random()*list.length)];
 const keys=map=>pick(Object.keys(map));
 const reasons=[];
 for(let i=0;i<50;i++){
  const c={seed,plan:keys(lib.plans),roof:keys(lib.roofs),profile:keys(lib.profiles),deck:keys(lib.decks),
   material:keys(lib.materials),theme:Number(keys(lib.themes))};
  for(const [k,list] of Object.entries(lib.sampling))c[k]=pick(list);
  const extension=lib.wingSampling;
  if(c.floors>1&&extension&&random()<extension.chance){
   const {wall,length}=sampleSide(lib,c,random);
   const roof=keys(lib.roofs),rise=roof==='flat'?0:pick(extension.rise);
   c.wings=[{wall,from:.6,to:length-.6,depth:pick(extension.depth),floors:c.floors-1,roof,rise}];
  }
  const outdoor=lib.deckSampling;
  if(outdoor&&random()<outdoor.chance){
   const {wall,length}=sampleSide(lib,c,random);
   c.decks=[{wall,floor:1+Math.floor(random()*c.floors),u:length/2,span:pick(outdoor.span),
    projection:pick(outdoor.projection),cover:random()<outdoor.coverChance}];
  }
  if(lib.finishSampling){
   const palette=randomStream(Math.imul(seed+1,0x71aeca1));
   const select=items=>items[Math.floor(palette()*items.length)];
   c.finish=select(c.wings?[...lib.finishSampling,'wings']:lib.finishSampling);
   c.secondary=select(Object.keys(lib.materials));
  }
  if(lib.detailSampling){
   const draw=randomStream(Math.imul(seed+1,0x72626f));
   for(const k of ['grid','casing']){
    const list=lib.detailSampling[k];
    c[k]=list[Math.floor(draw()*list.length)];
   }
  }
  try{return {house:generate(lib,c),reasons}}catch(e){
   if(!(e instanceof Constraint))throw e;
   reasons.push(e.message);
  }
 }
 throw new Constraint('50 отказов. '+reasons.at(-1));
}

export function roofTriangles(h,T){
 if(h.interface26){
  const top=blockTriangles({pts:h.storeys[1].pts,planes:h.planes},T);
  return top.concat(h.interface26.triangles.map(tri=>tri.map(([x,z])=>[x,h.c.level,-z])));
 }
 if(h.decor?.rooftop?.triangles)return h.decor.rooftop.triangles;
 return [h,...(h.blocks??[])].flatMap(b=>blockTriangles(b,T));
}
function blockTriangles(h,T){
 if(h.roofForm?.triangles)return h.roofForm.triangles;
 const points=h.pts.map(p=>new T.Vector2(...p)),triangles=[];
 for(const ids of T.ShapeUtils.triangulateShape(points,[])){
  for(const a of h.planes){
   let part=ids.map(i=>h.pts[i]);
   for(const b of h.planes)if(b!==a)part=clip(part,p=>roofAt([a],...p)-roofAt([b],...p));
   for(let i=2;i<part.length;i++){
    const corners=[part[0],part[i-1],part[i]];
    if(Math.abs(turn(...corners))>eps)triangles.push(corners.map(([x,z])=>[x,roofAt([a],x,z),-z]));
   }
  }
 }
 return triangles;
}

function actualDoors(w,level){
 return w.openings.filter(o=>o.kind!=='window').sort((a,b)=>Math.floor(a.b/level)-Math.floor(b.b/level)||a.u-b.u);
}
export function ridgeImage(h,index){
 const w=h.walls[index],g=h.composition.walls[index].gable;
 check(g,'На стене нет фронтона');
 const {max,height}=bounds(w),L=w.length;
 const axis=(u,color,dashed=true)=>'<path d="M'+u+' '+(-max-.2)+'v'+(height+.4)+'" stroke="'+color+'" stroke-width=".054" '+(dashed?'stroke-dasharray=".19 .09"':'')+'/>';
 let s=wallMarkup(h,w,true);
 if(w.join){
  s+='<polyline points="'+coords(w.join.top)+'" fill="none" stroke="#ad6500" stroke-width=".08"/>';
  s+=axis((w.join.from+w.join.to)/2,'#ad6500');
 }
 s+=axis(L/2,'#465258');
 for(const o of actualDoors(w,h.c.level))s+=axis(o.u,'#087abe');
 s+=axis(g.u,'#c10254',false);
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[-.2,-max-.4,L+.4,height+.8].join(' ')+'"><defs>'+patterns(h)+'</defs>'+s+'</svg>';
}
