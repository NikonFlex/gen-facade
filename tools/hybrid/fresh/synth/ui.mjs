import {editor21} from './editor21.mjs';
import {shortlist} from './shortlist.mjs';
const el=id=>document.getElementById(id);
el('offline').hidden=location.protocol==='file:';
el('links21').hidden=location.protocol==='file:';
const form=el('form'),stage=el('stage'),scene=new T.Scene();
const renderer=new T.WebGLRenderer({alpha:true,canvas:el('stage').firstElementChild,antialias:true});
const camera=new T.OrthographicCamera(-1,1,1,-1,.1,250);
renderer.setPixelRatio(Math.min(2,devicePixelRatio));
Object.assign(renderer.shadowMap,{enabled:true,type:T.PCFSoftShadowMap});
const sun=new T.DirectionalLight(0xfff1d8,2.25);
sun.position.set(-14,21,11);
sun.castShadow=true;
Object.assign(sun.shadow.camera,{left:-24,right:24,top:24,bottom:-24,far:80});
sun.shadow.mapSize.set(2048,2048);sun.shadow.normalBias=.018;
const sky21=new T.HemisphereLight(0xfffcf7,0xd3dedc,1.8);
scene.add(sky21,sun);
let current,group,revision=0,angle=.56,lift=.36,zoom=1,drag,locked=null,points=null,colors={},briefInput={};
const controls={};
const exportsList=['saveWall21','glb','json','svg','settings'];
let syncProjectAddress,acceptedRoles;
function projectAddress25(snapshot,encode,message){
 stage.addEventListener('lostpointercapture',()=>sync());
 function write(){
  const url=new URL(location.href);
  url.search='';url.hash=encode(snapshot());
  if(url.href!==location.href)history.replaceState(null,'',url);
  return url.href;
 }
 function sync(explicit=false){
  if(!explicit&&!location.hash.startsWith('#gf25='))return;
  if(!explicit&&drag&&stage.hasPointerCapture(drag.pointerId))return;
  try{return write()}
  catch{message('Адрес проекта не обновлён. Сохраните проект в JSON перед перезагрузкой.')}
 }
 return sync;
}
function paint(){
 if(!current)return;
 syncProjectAddress?.();
 const sky=modes21[current.decor?.effects.time??'day'];
 sky21.intensity=sky.ambient;stage.style.background=sky.sky;
 if(!current.metrics.shade)sun.intensity=sky.sun;
 const {c}=current,w=stage.clientWidth,h=stage.clientHeight,ratio=w/h;
 if(studio?.frame(ratio)){
  camera.updateProjectionMatrix();renderer.setSize(w,h,false);renderer.render(scene,camera);return;
 }
 const radius=Math.hypot(current.extent.width,current.extent.depth+(c.site?c.site.depth+.3:3))/2;
 const size=Math.max(radius*1.14/ratio,(current.eaves+c.rise+c.base+radius*2*Math.sin(lift))*.56)/zoom;
 Object.assign(camera,{left:-size*ratio,right:size*ratio,top:size,bottom:-size});
 const y=(current.eaves+(c.roof==='flat'?0:c.rise)-c.base-current.extent.depth*c.grade/100)/2;
 camera.position.set(65*Math.sin(angle)*Math.cos(lift),y+65*Math.sin(lift),65*Math.cos(angle)*Math.cos(lift));
 camera.lookAt(0,y,0);camera.updateProjectionMatrix();renderer.setSize(w,h,false);renderer.render(scene,camera);
}
new ResizeObserver(paint).observe(stage);
stage.onpointerdown=e=>{if(e.target.closest("button"))return;stage.setPointerCapture(e.pointerId);drag=e};
stage.onpointermove=e=>{
 if(!drag||!stage.hasPointerCapture(e.pointerId))return;
 angle-=(e.clientX-drag.clientX)*.01;lift=Math.max(.04,Math.min(1.48,lift+(e.clientY-drag.clientY)*.007));drag=e;paint();
};
el('front').onclick=()=>{angle=0;lift=.09;paint()};
el('back').onclick=()=>{angle=Math.PI+.5;lift=.42;paint()};
el('zoom').onclick=()=>{zoom=zoom===1?1.52:1;el('zoom').textContent=zoom===1?'Ближе':'Дальше';paint()};
function field(key,title,map,wide=false){
 const name=document.createElement('label'),node=document.createElement(map?'select':'input');
 name.textContent=title;
 if(wide)name.className='wide';
 if(map)for(const [id,v] of Object.entries(map))node.add(new Option(v.name??v.title??v,id));
 else{
  const [min,max]=lib.limits[key];
  Object.assign(node,{type:'number',min,max,step:['seed','floors'].includes(key)?1:.05});
 }
 name.append(node);form.append(name);node.id=key;controls[key]=node;
}
const heading=t=>{const h=document.createElement('h3');h.textContent=t;form.append(h)};
field('plan','Контур',lib.plans,true);
for(const [k,t] of Object.entries({width:'Ширина',depth:'Глубина',grade:'Уклон, %',base:'Цоколь у входа',floors:'Этажи',level:'Высота этажа'}))field(k,t);
form.insertAdjacentHTML('beforeend',`
 <button class="wide" id="addUpper">Отдельный второй этаж · скопировать низ</button>
 <label class="wide" id="upperLabel">Верх · x вправо, y в глубину, м
 <textarea rows="5" id="upper"></textarea>
 По паре чисел через пробел на строку, без повтора первой точки. Для применения выйдите из поля.</label>
 <button class="wide" id="removeUpper">Повторять контур первого этажа</button>
 <small class="wide" id="upperHint"></small>`);
el('addUpper').onclick=()=>update({...read(),upper:current.pts});
el('removeUpper').onclick=()=>{
 const c=read();
 delete c.upper;
 update(c);
};
field('roof','Кровля',lib.roofs);field('rise','Подъём крыши');
field('gableForm','Форма крыши',{'':'Обычная',half:'Полувальма',cross:'Пересекающиеся щипцы',compound:'Составная вальма'},true);
field('breakRun','Излом · доля пути от края');field('fold','Усиление уклона · 0 без излома');
field('coverRatio','Доля вылета навесов',null,true);
field('deck','У входа',lib.decks,true);field('span','Ширина площадки');field('projection','Вылет');
form.insertAdjacentHTML('beforeend','<label class="wide"><input type="checkbox" id="canopy"> Козырёк у входа</label><div class="fields" id="deckFields"></div><button id="addDeck" class="wide">+ Терраса или балкон</button><div class="fields" id="wingFields"></div><button class="wide" id="addWing">+ Пристроить крыло</button>');
form.insertAdjacentHTML('beforeend','<label class="wide"><input type="checkbox" id="keepOther" checked> При добавлении сохранить окна остальных стен дома</label><button class="wide" id="freeOther" hidden>Освободить сохранённые стены</button>');
let roleRestore;
heading('Оси · доля ширины слева');
field('entryAt','Вход');field('ridgeAt','Конёк');
field('order','Приоритет на первой стене',lib.layout.order,true);
field('entryGap','Минимум от окна до входа, м',null,true);
heading('Фасады');
const goals=['roof','trim'];
for(const k of goals){
 const label=k==='roof'?'Крыша':'Рамы';
 form.insertAdjacentHTML('beforeend','<label>'+label+' · цель ΔE OK<input id="goal'+k+'" type="number" step=".01" min="0" max="1" placeholder="По палитре"></label>');
}
field('theme','Палитра',lib.themes,true);
form.insertAdjacentHTML('beforeend','<div id="chips" class="wide"></div>');
const coverings=Object.fromEntries(Object.entries(lib.materials).map(([k,m])=>[k,m.title??lib.materialNames[k]??k]));
field('material','Основное покрытие',coverings,true);
field('finish','Зона акцента',lib.finishes,true);
field('secondary','Акцентное покрытие',coverings,true);
form.insertAdjacentHTML('beforeend','<label class="wide"><input type="checkbox" id="texture"> Рисунок материалов</label><button id="clearBands" class="wide" hidden>Убрать полосы из JSON</button>');
field('composition','Расположение окон',lib.compositions,true);
field('rhythm','Ритм',lib.layout.rhythm,true);
form.insertAdjacentHTML('beforeend','<label class="wide">Цель по площади окон, % · без дверей<input type="number" step="0.5" min="0.5" max="99" id="target" placeholder="Автоматически"></label>');
field('grid','Переплёт',lib.grids,true);
field('casing','Снаружи окна',lib.casings,true);
field('profile','Окна',lib.profiles,true);field('pitch','Шаг осей');field('seed','Seed');
form.insertAdjacentHTML('beforeend','<label class="wide"><input type="checkbox" id="lock"> Закрепить проёмы на стенах</label>');
form.insertAdjacentHTML('beforeend','<label class="wide">При конфликте наличников<select id="trimScope"><option value="">Отклонить</option><option value="house">Заменить на всём доме</option><option value="wall">На всей стене</option><option value="floor">На всём этаже</option><option value="window">Только у конфликтующих окон</option></select></label>');
function read(){
 const c={...briefInput,texture:el("texture").checked,wings:readParts("wing"),decks:readParts("deck"),canopy:el("canopy").checked,fixed:locked,points,colors};
 const active=goals.filter(k=>el('goal'+k).value!=='');
 c.paletteTarget=active.length?Object.fromEntries(active.map(k=>[k,el('goal'+k).valueAsNumber])):null;
 c.target=el('target').value===''?null:el('target').valueAsNumber/100;
 for(const [k,node] of Object.entries(controls))c[k]=typeof lib.defaults[k]==='number'?(node.value===''?NaN:Number(node.value)):node.value;
 if(!c.gableForm)delete c.gableForm;
 return c;
}
function fill(c){
 for(const [k,node] of Object.entries(controls))node.value=c[k]??'';
 el('upper').value=(c.upper??[]).map(p=>p.join(' ')).join('\n');
 for(const k of goals)el('goal'+k).value=c.paletteTarget?.[k]??'';
 el("texture").checked=c.texture;
 briefInput={activity:c.activity,balanceGoal:c.balanceGoal,bay:c.bay,ridgeLock:c.ridgeLock,passageSize:c.passageSize,neighbours:c.neighbours,recess:c.recess,lightGoal:c.lightGoal,daylight:c.daylight,casingFit:c.casingFit,spacing:c.spacing,screens:c.screens,viewStudy:c.viewStudy,operable:c.operable,plot:c.plot,sightlines:c.sightlines,passages:c.passages,sunStudy:c.sunStudy,site:c.site,roofView:c.roofView,lineStudy:c.lineStudy,bands:c.bands,roles:c.roles,rooms:c.rooms,keep:c.keep};
 if(c.decor)briefInput.decor=c.decor;
 if(c.upper)briefInput.upper=c.upper;
 el('canopy').checked=c.canopy;
 partFields(c,'deck');partFields(c,'wing');
 el('target').value=c.target===null?'':+(c.target*100).toFixed(8);
 points=c.points;colors=c.colors;locked=c.fixed;
 syncLocks(c);
}
function syncLocks(c){
 el('clearBands').hidden=!c.bands?.length;
 el('addDeck').disabled=!!locked||c.composition==='legacy';
 el('spacingExample').disabled=el('boundaryExample').disabled=el('screenExample').disabled=el('viewExample').disabled=el('operableExample').disabled=el('activityExample').disabled=el('streetExample').disabled=el('plotExample').disabled=el('sightExample').disabled=el('verandaExample').disabled=el('shadeExample').disabled=el('siteExample').disabled=el('roofExample').disabled=el('detailExample').disabled=el('finishExample').disabled=el('deckExample').disabled=el('wingExample').disabled=el('roomExample').disabled=!!locked;
 el('addWing').disabled=!!locked||c.floors<2||!!c.roles||c.composition==='legacy';
 for(const item of form.querySelectorAll('.fields input,.fields button,.fields select'))item.disabled=!!locked;
 el('freeOther').hidden=!c.keep?.length;
 el('freeOther').disabled=el('keepOther').disabled=!!locked;
 el('lock').checked=locked!==null;
 el('trimScope').disabled=!locked;
 el('trimScope').value=c.casingFit?.scope??'';
 el('bayShape').disabled=el('overWing').disabled=el('bayExample').disabled=el('notchShape').disabled=el('recessExample').disabled=el('lightExample').disabled=el('trimExample').disabled=!!locked;
 el('notchExamples').hidden=!!locked;
 for(const k of ['profile','composition','pitch','seed','variant','next','plan','width','depth','level','floors','deck'])el(k).disabled=!!locked;
 el('plan').disabled=!!locked||!!points;
 const separate=!!c.upper;
 el('floors').disabled=!!locked||separate;
 el('addUpper').hidden=separate;
 el('upperLabel').hidden=el('removeUpper').hidden=!separate;
 el('upper').disabled=el('removeUpper').disabled=!!locked;
 const hint=locked?'Снимите фиксацию проёмов для изменения контура.':
  c.floors!==2?'Для отдельного верха выберите два этажа.':
  c.gableForm||c.ridgeLock||c.roofView||c.decor?'Для отдельного верха нужна обычная крыша без привязок и декора.':
  c.finish!=='plain'||c.bands?.length?'Для отдельного верха нужна сплошная отделка.':
  !['none','terrace'].includes(c.deck)||c.decks?.length||c.screens?.length?'Оставьте вход или террасу первого этажа.':
  c.wings?.some(w=>w.roof!=='flat')?'Для отдельного верха нужны плоские крыши крыльев.':'';
 el('upperHint').textContent=hint;
 el('upperHint').hidden=!hint;
 el('addUpper').disabled=!!hint;
 const shape=el('gableForm');
 const gable=c.plan==='bar'&&c.roof==='gable'&&!c.points&&!c.bay&&!c.recess&&!c.ridgeLock&&!c.roofView;
 const compound=c.rise>0&&!c.roofView&&!c.ridgeLock&&!c.lightGoal&&!c.sunStudy&&!c.daylight&&!c.viewStudy;
 for(const option of shape.options)if(option.value)option.disabled=separate||!(option.value==='compound'?compound:gable);
 shape.disabled=separate||(!c.gableForm&&!gable&&!compound);
 el('rhythm').disabled=!!locked||c.composition==='legacy';
 el('target').disabled=!!locked;
 el('entryGap').disabled=el('entryAt').disabled=el('order').disabled=!!locked||c.composition==='legacy';
 el('breakRun').disabled=el('fold').disabled=el('ridgeAt').disabled=c.roof!=='gable';
 if(c.gableForm)el('fold').disabled=true;
 el('rise').disabled=c.roof==='flat';
 el('span').disabled=el('projection').disabled=c.deck==='none';
}
function display(h){
 const {c}=h;
 fill(c);paint();
 const wallChoice=el('wallExport21'),previous=wallChoice.value;
 wallChoice.replaceChildren(...h.walls.map(w=>new Option(w.index+1,w.index)));
 if(previous&&h.walls[previous])wallChoice.value=previous;
 const total=h.walls.reduce((n,w)=>n+w.openings.length,0);
 el('status').textContent=(c.points?'Свой контур':lib.plans[c.plan].name)+'　/　'+c.width+' × '+c.depth+' м　/　стен '+h.walls.length+'　/　проёмов '+total+'　/　seed '+c.seed;
 colorInputs(h.colors);
 if(c.paletteTarget||c.balanceGoal)el('finishBox').open=true;
 resetTrial(h);showActivity(h);showProjection(h);showRidge(h);showJoins(h);showNeighbours(h);showNotch(h);showLight(h);showSpacing(h);showBoundaries(h);showViews(h);showOperable(h);showPlot(h);showAxes(h);showShade(h);showSite(h);showRoof(h);showLines(h);showDetails(h);showFinishes(h);showMetrics(h);showRooms(h);showDecks(h);
 const e=h.extent;
 const outline=coords(h.storeys[0].pts.map(([x,z])=>[x,z-e.depth]));
 const patches=h.decks.map(d=>'<polygon points="'+coords(d.pts.map(([x,z])=>[x,z-e.depth]))+'" fill="#d79c68" stroke="#975524" stroke-width=".1"/>').join('');
 const front=Math.max(0,...h.decks.flatMap(d=>d.pts.map(p=>-p[1])));
 el('footprint').innerHTML='<svg viewBox="'+(e.left-1)+' -1 '+(e.width+2)+' '+(e.depth+front+2)+'"><polygon points="'+outline+'" fill="#aec6b8" stroke="#185449" stroke-width=".2"/>'+patches+'<path d="M0 '+e.depth+'h'+c.width+'" stroke="#b85127" stroke-width=".5"/></svg>';
 if(c.keep.length)el('status').textContent+='　/　закреплены стены '+c.keep.map(v=>v.wall+1).join(', ');
 if(c.wings.length)el('status').textContent+='　/　площади этажей '+h.storeys.map(s=>s.area.toFixed(1)).join(' · ')+' м²';
 el('drawing').innerHTML=sheet(h);
 el('code').value=JSON.stringify(c,null,2);
 el('error').hidden=true;
}
function cancel(e){
 ++revision;
 for(const id of exportsList)el(id).disabled=true;
 failure(e.message);
}
function restoreControls(){
 studio?.busy(false);
 for(const id of exportsList)el(id).disabled=false;
 el('pickLayouts').disabled=false;
}
function failure(message){
 if(studio&&current){
  roleRestore=acceptedRoles;
  display(current);
  restoreControls();
  el('error').textContent='Правка отклонена · '+message+'. Возвращены последние принятые настройки.';
  el('error').hidden=false;
  return;
 }
 clearOptions();el('pickLayouts').disabled=true;
 resetTrial(null);
 showActivity(null);
 el('dropBalance').hidden=!briefInput.balanceGoal;
 el('balanceMap').replaceChildren();el('balanceStats').textContent='';
 streetReport(null);
 el('notchSummary').textContent='';el('notchMap').replaceChildren();el('saveNotch').disabled=true;
 el('coverResult').textContent='';el('lightMap').replaceChildren();el('lightSummary').textContent='';el('saveLight').disabled=true;
 el('spaceRows').replaceChildren();el('spaceResult').replaceChildren();
 el('boundaryBox').hidden=true;el('saveBoundary').disabled=true;
 el('screenInfo').textContent='';
 el('viewMap').replaceChildren();el('viewStats').textContent='';el('saveView').disabled=true;
 el('operableList').replaceChildren();el('opNote').textContent='';
 el('plotMap').replaceChildren();el('plotStats').textContent='';el('plotTable').replaceChildren();el('savePlot').disabled=true;
 el('axisPlan').replaceChildren();el('axisStats').textContent='';el('saveAxes').disabled=true;
 el('shadeHead').hidden=true;el('noShade').disabled=false;
 el('noSite').disabled=false;el('sitePlot').replaceChildren();el('siteStats').textContent='';el('saveSite').disabled=true;
 el('roofBox').hidden=true;el('lineBox').hidden=true;
 el('error').hidden=false;el('error').textContent=message;
 el('status').textContent='Настройки отклонены. Экспорт отключён.';
 el('detailBox').hidden=true;el('finishBox').hidden=true;el('deckBox').hidden=true;el('roomBox').hidden=true;el('report').hidden=true;el('stats').replaceChildren();
 el('drawing').replaceChildren();el('footprint').replaceChildren();el('chips').replaceChildren();
 if(group){scene.remove(group);release(group);group=null}
 current=null;studio?.busy(true);showEditor21(null);showProjection(null);showRidge(null);showJoins(null);showNeighbours(null);renderer.clear();
}
async function update(input,history21,project){
 studio?.busy(true);
 clearOptions();el('pickLayouts').disabled=true;
 const rev=++revision;
 el('dropBalance').hidden=true;
 for(const id of exportsList)el(id).disabled=true;
 try{
  const h=generate(lib,input),outdoor=studio?.prepare(h,project);
  const next=await model(T,h,{ground:!outdoor?.land});
  if(rev!==revision){release(next);if(outdoor?.land)release(outdoor.land);return}
  if(studio)studio.commit(next,outdoor,project);
  if(group){scene.remove(group);release(group)}
  group=next;current=h;scene.add(group);display(h);showEditor21(h,history21);acceptedRoles=roleRestore;
  restoreControls();el('varyProfile').disabled=!!h.c.fixed;
  el('adaptArea').disabled=!!h.c.fixed||h.c.target!==null||h.c.composition==='legacy';
 }catch(e){
  if(rev!==revision)return;
  if(project&&current){
   studio.message('Проект не загружен · '+e.message);restoreControls();
  }else failure(e.message||'Ошибка построения');
 }
}
form.onchange=e=>{
 if(['ridgeAt','roof','plan'].includes(e.target.id))briefInput.ridgeLock=null;
 if(e.target.id==='upper'){
  const upper=e.target.value.trim().split(/\r?\n/).map(line=>line.trim().split(/\s+/).map(Number));
  return update({...read(),upper});
 }
 if(e.target.id==='roof'||(e.target.id==='plan'&&el('gableForm').value!=='compound'))el('gableForm').value='';
 if(e.target.id==='gableForm'&&e.target.value){
  el('fold').value=0;
  if(e.target.value==='compound')el('roof').value='hip';
 }
 if(e.target.id==='plan'){briefInput.bay=null;briefInput.recess=null}
 if(e.target.dataset.key==='across')el('deck'+e.target.dataset.index+'projection').disabled=e.target.value!=='';
 if(['rise','roof'].includes(e.target.id)&&briefInput.roofView){
  const {target,...camera}=briefInput.roofView;
  briefInput.roofView=camera;
 }
 if(e.target.id==='roof'&&e.target.value!=='gable')el('fold').value=0;
 if(['roof','gableForm'].includes(e.target.id)&&el('roof').value!=='gable'&&el('order').value==='gable')el('order').value='observe';
 if(e.target.id==='composition'&&e.target.value==='legacy'&&!locked){el('entryAt').value=.5;el('entryGap').value=0}
 if(['theme','goalroof','goaltrim'].includes(e.target.id))briefInput.balanceGoal=null;
 if(e.target.id==='theme'){
  colors={};
  for(const k of goals)el('goal'+k).value='';
 }
 if(e.target.id==='trimScope')briefInput.casingFit=e.target.value?{...briefInput.casingFit,scope:e.target.value}:null;
 if(e.target.id==='lock'){
  locked=e.target.checked&&current?current.walls.map(w=>w.openings):null;
  if(locked){
   roleRestore={...briefInput};delete roleRestore.decor;
   briefInput.roles=current.brief.roles;briefInput.keep=[];
  }else if(roleRestore!==undefined){briefInput={...roleRestore,...(briefInput.decor?{decor:briefInput.decor}:{}),activity:briefInput.activity,balanceGoal:briefInput.balanceGoal,ridgeLock:briefInput.ridgeLock,neighbours:briefInput.neighbours,daylight:briefInput.daylight,spacing:briefInput.spacing,screens:briefInput.screens,viewStudy:briefInput.viewStudy,operable:briefInput.operable,plot:briefInput.plot,sightlines:briefInput.sightlines,sunStudy:briefInput.sunStudy,site:briefInput.site,roofView:briefInput.roofView,lineStudy:briefInput.lineStudy};roleRestore=undefined}
 }
 if(!locked)briefInput.casingFit=null;
 if(!locked||['canopy','coverRatio'].includes(e.target.id))briefInput.lightGoal=null;
 if(e.target.dataset.key==='roof'){
  const rise=el('wing'+e.target.dataset.index+'rise');
  if(e.target.value==='flat')rise.value=0;
  else if(Number(rise.value)===0)rise.value=1;
 }
 syncLocks(read());update(read());
};
el('apply').onclick=()=>{
 try{roleRestore=undefined;update(JSON.parse(el('code').value))}
 catch(e){cancel(e)}
};
el('detailExample').onclick=()=>{
 angle=.44;lift=.25;zoom=1;el('zoom').textContent='Ближе';el('detailBox').open=true;update(lib.detailExample);
};
el('finishExample').onclick=()=>{
 angle=.62;lift=.28;zoom=1;el('zoom').textContent='Ближе';el('finishBox').open=true;update(lib.finishExample);
};
el('clearBands').onclick=()=>{
 briefInput.bands=[];
 if(roleRestore)roleRestore.bands=[];
 update(read());
};
el('swapPaint').onclick=()=>{
 briefInput.balanceGoal=null;
 const {roof,trim}=current.colors;
 for(const k of goals)el('goal'+k).value='';
 el('theme').value=current.metrics.finishes.palette.selected;
 colors={...colors,trim:roof,roof:trim};update(read());
};
el('toggleTexture').onclick=()=>el('texture').click();
el('verandaExample').onclick=()=>{
 angle=3.36;lift=.62;zoom=1;el('zoom').textContent='Ближе';el('deckBox').open=true;update(lib.verandaExample);
}
el('deckExample').onclick=()=>{
 angle=2.49;lift=.34;zoom=1;el('zoom').textContent='Ближе';el('deckBox').open=true;update(lib.deckExample);
};
el('wingExample').onclick=()=>{
 angle=2.1;lift=.44;zoom=1;el('zoom').textContent='Ближе';update(lib.wingExample);
};
el('roomExample').onclick=()=>{
 angle=.58;lift=.28;zoom=1;el('zoom').textContent='Ближе';
 el('roomBox').open=true;update(lib.roomExample);
};
el('reset').onclick=()=>{angle=.56;lift=.36;zoom=1;el('zoom').textContent='Ближе';update({})};
el('variant').onclick=()=>{const c=read();c.seed=(c.seed+7919)%1000000;update(c)};
el('next').onclick=()=>{
 angle=.55;lift=.38;
 try{update(sample(lib,Math.floor(Math.random()*1e6)).house.c)}
 catch(e){cancel(e)}
};
function download(text,ext,type,seed=current.c.seed){
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob([text],{type}));link.download='GF2-'+seed+'.'+ext;link.click();
 setTimeout(()=>URL.revokeObjectURL(link.href),10000);
}
el('saveWall21').onclick=()=>{
 const index=Number(el('wallExport21').value);
 download(elevation21(current,current.walls[index]),'wall-'+(index+1)+'.svg','image/svg+xml');
};
el('svg').onclick=()=>download(sheet(current),'svg','image/svg+xml');
el('json').onclick=()=>download(JSON.stringify(current,null,2),'json','application/json');
el('settings').onclick=()=>download(JSON.stringify(current.c,null,2),'settings.json','application/json');
el('lineExample').onclick=()=>selectLine(0,[]);
el('lineWall').onchange=e=>selectLine(+e.target.value,[]);
el('saveLines').onclick=()=>download(lineImage(current),'lines.svg','image/svg+xml');
el('shadeExample').onclick=()=>{
 angle=.32;lift=.34;zoom=1;el('zoom').textContent='Ближе';
 update(lib.shadeExample);
};
el('shadeHour').onchange=()=>renderHour(current);
el('saveShade').onclick=()=>download(shadeImage(current,+el('shadeHour').value),'shade.svg','image/svg+xml');
el('noShade').onclick=()=>{briefInput.sunStudy=null;update(read())};
el('applyShade').onclick=()=>{
 try{briefInput.sunStudy=readShade();update(read())}catch(e){cancel(e)}
};
el('siteExample').onclick=()=>{
 angle=.38;lift=.61;zoom=1;el('zoom').textContent='Ближе';
 update(lib.siteExample);
};
el('saveSite').onclick=()=>download(approachImage(current),'site.svg','image/svg+xml');
el('noSite').onclick=()=>{briefInput.site=null;update(read())};
el('applySite').onclick=()=>{
 try{
  const num=id=>el('site'+id).valueAsNumber;
  const site={depth:num('Depth'),gate:num('Gate'),gateWidth:num('Opening'),width:num('Width'),eye:num('Eye'),
   mode:el('siteMode').value,obstacles:JSON.parse(el('siteBlocks').value)};
  briefInput.site=site;update(read());
 }catch(e){cancel(e)}
};
el('roofExample').onclick=()=>{
 angle=1.05;lift=.35;zoom=1;el('zoom').textContent='Ближе';
 update({...lib.wingExample,roof:'gable',ridgeAt:.42,fold:.55,roofView:cameraSettings()});
};
el('fitRoof').onclick=()=>{
 const input=el('roofTarget');
 if(input.value===''||!input.reportValidity()){input.focus();return}
 compareRoof({...current.c.roofView,target:input.valueAsNumber/100});
};
el('clearRoof').onclick=()=>{
 const {target,...camera}=current.c.roofView;
 compareRoof(camera);
};
el('cameraView').onclick=()=>compareRoof(cameraSettings());
el('roofFront').onclick=()=>compareRoof({azimuth:0,elevation:0});
el('roofSide').onclick=()=>compareRoof({azimuth:90,elevation:0});
el('roofTop').onclick=()=>compareRoof({azimuth:0,elevation:90});
el('saveRoof').onclick=()=>download(roofImage(current),'roof.svg','image/svg+xml');
el('trimExample').onclick=()=>{
 const h=generate(lib,lib.trimExample);
 roleRestore=undefined;
 el('detailBox').open=true;
 update({...h.c,roles:h.brief.roles,fixed:h.walls.map(w=>w.openings),casing:'crown',casingFit:{scope:'window'}});
};
function openExample(){
 if(location.hash.startsWith('#input=')){
  try{update(JSON.parse(decodeURIComponent(location.hash.slice(7))))}catch(e){cancel(e)}
  return;
 }
 if(location.hash==='#choices'){el('choices').open=true;update({width:16,depth:10,deck:'none',seed:101}).then(()=>{if(current){el('varyProfile').checked=true;el('pickLayouts').click()}});return}
 if(location.hash==='#projection'){el('overWing').click();return}
 if(location.hash==='#pediment'){el('ridgeExample').click();return}
 if(location.hash==='#joins'){el('joinExample').click();return}
 if(location.hash==='#neighbours'){el('neighbourExample').click();return}
 if(location.hash==='#recess'){el('recessExample').click();return}
 if(location.hash==='#daylight'){el('lightExample').click();return}
 if(location.hash==='#casing'){el('trimExample').click();return}
 if(location.hash==='#spacing'){el('spacingExample').click();return}
 if(location.hash==='#boundaries'){el('boundaryExample').click();return}
 if(location.hash==='#screens'){el('screenExample').click();return}
 if(location.hash==='#views'){el('viewExample').click();return}
 if(location.hash==='#operable'){el('operableExample').click();return}
 if(location.hash==='#street'){el('streetExample').click();return}
 if(location.hash==='#balance'){el('balanceExample').click();return}
 if(location.hash==='#activity'){el('activityExample').click();return}
 if(location.hash==='#trial'){el('trialDemo').click();return}
 if(location.hash==='#plot'){el('plotExample').click();return}
 if(location.hash==='#axes'){el('sightExample').click();return}
 if(location.hash==='#veranda'){el('verandaExample').click();return}
 if(location.hash==='#shade'){el('shadeExample').click();return}
 if(location.hash==='#site'){el('siteExample').click();return}
 if(location.hash==='#roof'){el('roofExample').click();return}
 if(location.hash==='#lines'){el('lineExample').click();return}
 if(location.hash==='#details')el('detailExample').click();
 else if(location.hash==='#finishes')el('finishExample').click();
 else if(location.hash==='#decks')el('deckExample').click();
 else if(location.hash==='#wings')el('wingExample').click();
 else if(location.hash==='#rooms')el('roomExample').click();
 else update({});
}
if(!lib.houses)window.addEventListener('hashchange',openExample);

el('glb').onclick=async()=>{
 const token=revision,seed=current.c.seed;
 el('glb').disabled=true;
 try{
  const bytes=await new GLTFExporter().parseAsync(group,{binary:true});
  if(token===revision)download(bytes,'glb','model/gltf-binary',seed);
 }catch(e){
  if(token===revision){el('error').hidden=false;el('error').textContent='Ошибка GLB · '+e.message}
 }finally{if(token===revision)el('glb').disabled=false}
};

function colorInputs(values){
 const labels={main:'Стена',roof:'Кровля',plinth:'Цоколь',trim:'Рамы',accent:'Акцент и площадки',door:'Дверь',glass:'Стекло'};
 el('chips').replaceChildren();
 for(const [k,v] of Object.entries(values)){
  const input=document.createElement('input');
  input.type='color';input.value=v;input.title=labels[k]+' '+v;
  input.setAttribute('aria-label',labels[k]);
  input.onchange=()=>{colors={...colors,[k]:input.value}};
  el('chips').append(input);
 }
}

function showDetails(h){
 const fit=h.metrics.casingFit;
 const notes=[];
 if(fit){
  const count=fit.items.length;
  notes.push('Заменено обрамление у '+fit.changed+' из '+count+' окон. Проёмы закреплены.');
  for(const item of fit.items.filter(x=>x.casing!==fit.requested)){
   const why=fit.failures.filter(f=>f.wall===item.wall&&f.index===item.index).map(f=>f.reason);
   notes.push('Стена '+(item.wall+1)+' · этаж '+item.floor+' · ось '+item.u.toFixed(2)+' м · '+lib.casings[item.casing].name+' · '+([...new Set(why)].join(', ')||'вместе с группой'));
  }
 }
 el('trimInfo').textContent=notes.join('\n');
 const pick=el('windowPick'),prior=pick.value;
 pick.replaceChildren();
 for(const w of h.walls)for(const [i,o] of w.openings.entries()){
  if(o.kind!=='window')continue;
  const title='Стена '+(w.index+1)+' · этаж '+(1+Math.floor(o.b/h.c.level))+' · ось '+o.u.toFixed(2)+' м';
  pick.add(new Option(title,w.index+' '+i));
 }
 el('detailBox').hidden=!pick.length;
 if(!pick.length)return;
 if([...pick.options].some(o=>o.value===prior))pick.value=prior;
 pick.onchange=()=>{
  const [wall,index]=pick.value.split(' ').map(Number);
  const d=h.metrics.details[wall],o=h.walls[wall].openings[index];
  detailZoom(h,o,d.items[index],h.metrics.operable?.walls[wall][index],d.gaps.filter(g=>g.i===index||g.j===index));
 };
 pick.onchange();
}
function detailZoom(h,o,d,sashes,gaps){
 const size=v=>Math.round(1000*v);
 const dims=p=>size(p.width)+' × '+size(p.t-p.b)+' мм';
 const space=p=>size(p.before)+' → '+size(p.after)+' мм';
 const {u,b,t,width}=d.outer,x=u-width/2-.2;
 const view=[x,-t-.2,width+.4,t-b+.4].join(' ');
 el('detailZoom').innerHTML='<svg viewBox="'+view+'"><rect x="'+x+'" y="'+(-t-.2)+'" width="'+(width+.4)+'" height="'+(t-b+.4)+'" fill="'+h.colors.main+'"/>'+panes(o,h.colors,d,sashes)+'</svg>';
 const near=gaps.slice().sort((a,b)=>a.after-b.after)[0];
 el('detailStats').textContent=['Проём '+dims(d.inner),'С обрамлением '+dims(d.outer),
  'Стёкол '+d.cells.length+' · '+d.glass.toFixed(2)+' м²','До угла '+space(d.edge),
  near?'До соседнего проёма '+space(near):'Нет соседнего проёма по высоте',
  'Фон образца — основной цвет стены.'].join('\n');
}
function paintRows(h,f){
 const rows=new Map();
 for(const z of [{...f,exposed:f.exposedMain,material:h.c.material,color:h.colors.main},...f.zones]){
  if(z.exposed<1e-8)continue;
  const key=z.material+z.color.toLowerCase();
  if(!rows.has(key))rows.set(key,{...z,area:0});
  rows.get(key).area+=z.exposed;
 }
 return rows;
}
function showFinishes(h){
 showBalance(h);
 const f=h.metrics.finishes,rows=paintRows(h,f);
 const {candidates,selected}=f.palette,chosen=candidates.find(v=>v.id===selected);
 const name=lib.themes[selected].name;
 el('paintSelection').textContent=name+' · крыша по площади стен '+chosen.roof.toFixed(3)+' · рамы по длине контакта '+(chosen.trim?.toFixed(3)??'—')+
  (candidates.length>1?' · тем '+candidates.length+', сумма отклонений '+chosen.loss.toFixed(3):'')+
  (Object.keys(h.c.colors).length?' · ручные цвета сохранены':'');
 el('finishBox').hidden=false;
 const list=el('shortlist');
 list.replaceChildren();
 if(candidates.length>1)for(const v of candidates.filter(v=>v.loss!==null).sort((a,b)=>a.loss-b.loss).slice(0,3)){
  const li=document.createElement('li');
  li.textContent=lib.themes[v.id].name+' · крыша '+v.roof.toFixed(3)+' · рамы '+(v.trim?.toFixed(3)??'—');
  if(v.offset!=null)li.textContent+=' · центр '+(v.offset*100).toFixed(2)+'% · минимум ΔL '+v.minContrast.toFixed(3);
  if(v.id===selected)li.style.fontWeight='bold';
  list.append(li);
 }
 el('toggleTexture').textContent=h.c.texture?'Без рисунка':'Вернуть рисунок';
 el('swapPaint').disabled=h.colors.roof===h.colors.trim;
 paintTable(rows,f.exposed);
}
function paintTable(rows,total){
 const table=document.createElement('table');
 table.innerHTML='<thead><tr><th>Покрытие</th><th>м²</th><th>Доля</th><th>ΔE OK · крыша</th><th>ΔE OK · рамы</th></tr></thead>';
 for(const z of rows.values()){
  const tr=table.insertRow();
  for(const v of [coverings[z.material],z.area.toFixed(1),(100*z.area/total).toFixed(1)+'%',z.roof.delta.toFixed(3),z.trim.delta.toFixed(3)])tr.insertCell().textContent=v;
  tr.cells[0].style.borderLeft='12px solid '+z.color;
 }
 el('finishList').className='scroll';el('finishList').replaceChildren(table);
}
function showMetrics(h){
 const {metrics:m,choice}=h;
 const pct=v=>(100*v).toFixed(1)+'%';
 const title=choice.mode==='fixed'?'По заданным проёмам':choice.selected??'Исходная сетка';
 el('stats').textContent=title+'　·　окон '+m.windows+'　·　площадь окон '+pct(m.windowRatio)+'　·　стекло окон '+pct(m.glassRatio)+'　·　стен без окон '+m.noWindows;
 el('report').hidden=false;
 const table=el('numbers');
 table.replaceChildren();
 function row(name,r,blank){
  const tr=table.insertRow();
  for(const item of [name,r.windows,pct(r.windowRatio),pct(r.glassRatio),pct(r.openRatio),r.frequency.toFixed(2),blank])tr.insertCell().textContent=item;
 }
 row('Весь дом',m,'—');
 m.walls.forEach((w,i)=>{
  row((h.walls[i].block?'Крыло '+h.walls[i].block+' · ':'')+(i+1)+' · '+lib.layout.roles[w.role].name,w,'—');
  for(const level of w.levels)row('↳ Этаж '+level.floor,level,level.longestBlank.toFixed(2));
 });
 const goal=el('explain');
 goal.textContent=choice.mode!=='search'?'Сравнение вариантов выключено.':(h.brief.assumed?'Роли стен предположены по форме дома. ':'Роли стен заданы. ')+
  'Ритм · '+lib.layout.rhythm[h.brief.rhythm]+'. Меньше штраф за отклонения от настроек площади, частоты, ритма и совпадения осей — выше место. При равенстве берётся первый вариант. Это не оценка красоты.';
 if(choice.mode==='search'&&['clear','avoid'].includes(h.metrics.sightlines?.goal))goal.textContent+=' После выбора раскладки меняются только оси свободных окон заданного этажа. Из этих сдвигов и исходной раскладки выбирается целевое число сквозных осей, при равенстве — меньший штраф.';
 if(choice.candidates.some(v=>v.roomRatios))goal.textContent+=' Сначала сравнивается наибольший выход за допуск по комнатам ('+pct(lib.layout.roomTolerance)+ ' от площади пола), затем сумма штрафов.';
 if(m.spacing)goal.textContent+=' Баллы кандидатов даны до отдельного выбора шага. Применённая сетка показана в блоке осей.';
 const f=h.composition.walls[0],meters=v=>v==null?'—':v.toFixed(2)+' м',sym=v=>v==null?'—':pct(v);
 goal.textContent+=' Первая стена · середина '+meters(f.axis)+', вход '+meters(f.entry)+', вершина '+meters(f.gable?.u)+
  '. Совпадение окон с отражением относительно середины '+sym(f.windowMirror)+', относительно входа '+sym(f.entryWindows)+'.';
 el('ranking').replaceChildren();
 for(const v of choice.candidates){
  const li=document.createElement('li');
  li.textContent=v.name+' · '+(v.rejection??(v.windows+' окон, '+pct(v.ratio)+' стены, штраф '+v.score.toFixed(3)+', в том числе за композицию '+(lib.layout.weights.order*v.loss.order).toFixed(3)+(v.roomRatios?', за комнаты '+(lib.layout.weights.rooms*v.loss.rooms).toFixed(3):'')));
  if(v.axisBase)li.textContent+=' · исходная раскладка для подбора осей';
  if(v.through!=null)li.textContent+=' · свободных осей '+v.through;
  if(v.roomRatios)li.textContent+=' · за допуском '+(100*v.outside).toFixed(2)+' п. п.';
  if(v.name===choice.selected)li.style.fontWeight='bold';
  el('ranking').append(li);
 }
}

function roomTarget(r,index,h){
 const label=document.createElement('label'),input=document.createElement('input');
 label.textContent='Цель по стеклу, % пола';
 Object.assign(input,{type:'number',step:.5,min:.5,placeholder:'Без цели',disabled:!!locked});
 if(r.glassTarget!==null)input.value=+(100*r.glassTarget).toFixed(6);
 input.onchange=()=>{
  const rooms=structuredClone(h.c.rooms);
  const items=rooms.filter(z=>r.id!==null?z.id===r.id:
   z.wall===r.zones[0].wall&&z.floor===r.floor&&z.from===r.zones[0].from);
  for(const z of items)delete z.glassTarget;
  if(input.value!=='')items[0].glassTarget=input.valueAsNumber/100;
  const settings={...h.c,rooms};
  el('code').value=JSON.stringify(settings,null,2);
  update(settings);
 };
 input.id='roomGoal'+index;
 label.append(input);
 return label;
}
function showRooms(h){
 const list=el('roomList'),pct=x=>x===null?'—':(100*x).toFixed(1)+'%';
 el('roomBox').hidden=!h.metrics.rooms.length;
 list.replaceChildren();
 for(const [i,r] of h.metrics.rooms.entries()){
  const title=document.createElement('h3');
  title.textContent=(r.id??'Комната '+(i+1))+' · этаж '+r.floor;
  list.append(title);
  const info=document.createElement('p');
  info.textContent='Окна '+r.windowArea.toFixed(2)+' м² · стекло '+r.glassArea.toFixed(2)+' м² · стекло выхода '+r.exitGlass.toFixed(2)+' м²';
  if(r.floorArea!==null)info.textContent+=' · пол '+r.floorArea+' м² · стекло к полу '+pct(r.glassToFloor);
  if(r.error!==null)info.textContent+=' · отклонение от цели '+(100*r.error).toFixed(2)+' п. п.';
  list.append(info);
  if(r.floorArea!==null)list.append(roomTarget(r,i,h));
  const zones=document.createElement('ul');
  for(const z of r.zones){
   const li=document.createElement('li');
   const heights=z.formats.map(o=>o.sill.toFixed(2)+'–'+o.head.toFixed(2)).join(', ');
   li.textContent=(lib.layout.uses[z.use].name??z.use)+' · стена '+(z.wall+1)+' · стекло '+z.glassArea.toFixed(2)+' м² · '+(heights?'низ и верх, м '+heights:'без окон');
   zones.append(li);
  }
  list.append(zones);
 }
}

function showDecks(h){
 const table=el('deckList'),names={veranda:'Веранда',porch:'Крыльцо',balcony:'Балкон',terrace:'Терраса'};
 el('deckBox').hidden=!h.c.decks.length&&!h.c.canopy;
 const panel=el('passageReport');
 panel.replaceChildren();
 for(const r of h.metrics.links??[]){
  const p=document.createElement('p');
  p.textContent=(r.from??'Выход 1')+' ↔ '+(r.to??'Выход 2')+' · переходов по заданным связям с верандой '+r.withDeck+
   (r.known?', без неё '+(r.without??'пути нет')+', только внутри '+(r.inside??'пути нет')+'.':' · внутренние переходы неизвестны.');
  panel.append(p);
 }
 table.replaceChildren();
 for(const d of h.metrics.decks){
  const row=table.insertRow();
  for(const v of [names[d.type],d.other?[d.wall+1,d.other.wall+1].join(' ↔ '):d.wall+1,d.floor,+d.projection.toFixed(3),d.area.toFixed(2),d.coveredArea.toFixed(2),d.room??lib.layout.uses[d.use]?.name??'—'])row.insertCell().textContent=v;
 }
}
function readParts(kind){
 const parts=[];
 for(const node of el(kind+'Fields').querySelectorAll('[data-key]')){
  const {key,index}=node.dataset;
  parts[index]??={};
  if(key==='across'){
   if(node.value!=='')parts[index].across=node.valueAsNumber-1;
  }else if(key==='loggia'){if(node.checked)parts[index].loggia=true}
  else if(key==='cover')parts[index][key]=node.checked;
  else parts[index][key]=key==='roof'?node.value:node.valueAsNumber-(key==='wall'?1:0);
 }
 for(const d of parts)if(d.across!==undefined)delete d.projection;
 return parts;
}
function partFields(c,kind){
 const panel=el(kind+'Fields'),wing=kind==='wing',title=wing?'Крыло':'Площадка';
 panel.replaceChildren();
 const labels=wing?{wall:'Стена №',floors:'Этажей',from:'Начало, м',to:'Конец, м',depth:'Глубина, м',rise:'Подъём, м',roof:'Крыша'}:
  {wall:'Стена №',floor:'Этаж',u:'Ось от края, м',span:'Ширина, м',across:'Встречная стена № (веранда)',projection:'Вылет, м',cover:'Навес ',loggia:'Лоджия '};
 c[kind+'s'].forEach((part,i)=>{
  const heading=document.createElement('h3');
  heading.textContent=title+' '+(i+1);
  panel.append(heading);
  for(const [key,name] of Object.entries(labels)){
   const label=document.createElement('label'),node=document.createElement(key==='roof'?'select':'input');
   label.textContent=name;
   if(key==='roof')for(const [id,title] of Object.entries(lib.roofs))node.add(new Option(title,id));
   else if(key==='cover'||key==='loggia')Object.assign(node,{type:'checkbox',checked:!!part[key]});
   else Object.assign(node,{type:'number',step:['floor','floors','wall','across'].includes(key)?1:.1});
   node.value=key==='wall'?part.wall+1:key==='across'?(part.across===undefined?'':part.across+1):part[key]??1.6;
   if(key==='projection')node.disabled=part.across!==undefined;
   node.dataset.key=key;node.dataset.index=i;node.id=kind+i+key;
   label.append(node);panel.append(label);
  }
  const del=document.createElement('button');
  del.textContent=wing?'Убрать крыло':'Убрать площадку';
  del.onclick=()=>{
   const next=read();
   next[kind+'s'].splice(i,1);
   partFields(next,kind);update(next);
  };
  panel.append(del);
 });
}
el('addDeck').onclick=()=>{
 if(!current)return;
 const next=read();
 const eligible=current.walls.filter(w=>w.index&&!w.join&&w.length>=3&&!next.keep.some(k=>k.wall===w.index)&&next.roles?.[w.index]!=='blank');
 const w=eligible.find(w=>!current.decks.some(d=>d.wall===w.index))??eligible[0];
 if(!w){el('error').textContent='Нет свободной стены. Проверьте закрепление проёмов.';el('error').hidden=false;return}
 const floor=current.decks.some(d=>d.wall===w.index&&d.floor===1)&&((w.floors??next.floors)>1)?2:1;
 next.decks.push({wall:w.index,floor,u:w.length/2,span:Math.min(4,w.length-.9),projection:1.6,cover:false});
 partFields(next,'deck');update(next);
};
el('freeOther').onclick=()=>{
 briefInput.keep=[];update(read());
};
el('addWing').onclick=()=>{
 if(!current)return;
 const w=current.walls.find(w=>w.index&&!w.block&&!w.join&&w.length>=2.6);
 if(!w){el('error').textContent='Нет свободной грани длиной от 2,6 м';el('error').hidden=false;return}
 const next=read();
 if(el('keepOther').checked){
  next.keep=current.walls.filter(v=>!v.block&&v!==w).map(v=>({wall:v.index,openings:v.openings}));
  briefInput.keep=next.keep;el('freeOther').hidden=false;
 }
 next.wings.push({wall:w.index,from:.5,to:Math.floor((w.length-.5)*10)/10,depth:3,floors:1,roof:'flat',rise:0});
 partFields(next,'wing');update(next);
};
function selectLine(wall,hide){
 el('lineBox').open=true;
 update({...(current?.c??lib.detailExample),lineStudy:wall<0?null:{wall,hide}});
 el('lineBox').scrollIntoView({block:'start'});
}
function showLines(h){
 const r=h.metrics.lines,pick=el('lineWall'),keys=el('lineKeys');
 el('lineBox').hidden=false;
 pick.replaceChildren(new Option('Выберите стену',-1),...h.walls.map(w=>new Option('Стена '+(w.index+1),w.index)));
 pick.value=r?.wall??-1;
 keys.replaceChildren();
 el('saveLines').hidden=!r;
 el('linePlot').innerHTML=r?lineImage(h):'';
 el('lineStats').textContent='';
 if(!r)return;
 el('lineBox').open=true;
 for(const [k,name] of Object.entries(lineLabels)){
  const button=document.createElement('button'),off=r.hide.includes(k);
  button.textContent=(off?'＋ ':'✓ ')+name+' · '+r.boxes[2].delta[k];
  button.setAttribute('aria-pressed',String(!off));
  button.onclick=()=>selectLine(r.wall,off?r.hide.filter(v=>v!==k):[...r.hide,k]);
  keys.append(button);
 }
 const count=p=>p.total?p.hits+' из '+p.total:'—';
 el('lineStats').textContent=[
  'Оранжевый график показывает длину линий по полосам. Зелёные метки — оси окон.',
  'Пики по X · '+r.x.peaks.length+'   Совпало осей · '+count(r.x.centres)+'   Краёв · '+count(r.x.edges),
  'Пики по Y · '+r.y.peaks.length+'   Совпало отметок окон · '+count(r.y.edges)+'   Интервалы в этаж · '+(r.repeat??'—'),
  'Длина в метрах · горизонтали '+r.horizontal.toFixed(1)+'   вертикали '+r.vertical.toFixed(1)+'   наклонные '+r.sloping.toFixed(1),
  'Занятые клетки до и после сдвига сетки · '+[0,2,4].map(i=>r.boxes[i].size*1000+' мм — '+r.boxes[i].total+' / '+r.boxes[i+1].total).join('     '),
  'На кнопках указано, сколько клеток 200 мм освободится при отключении слоя на исходной сетке.'
 ].join('\n');
}
function cameraSettings(){
 return {azimuth:(angle*180/Math.PI)%360,elevation:lift*180/Math.PI};
}
function compareRoof(camera){
 if(!current)return;
 update({...current.c,roofView:{...camera,step:current.metrics.roofView?.step??.02}});
}
function showRoof(h){
 el('roofBox').hidden=false;
 const r=h.metrics.roofView,s=h.metrics.roofSection,text=[];
 el('fitRoof').disabled=!r;
 el('clearRoof').disabled=!r?.search;
 el('roofTarget').value=r?.search?+(r.search.target*100).toFixed(8):'';
 el('saveRoof').hidden=!r;
 el('roofPlot').innerHTML=r?roofImage(h):'';
 if(r){
  el('roofBox').open=true;
  text.push('Доля крыши · '+(100*r.share).toFixed(1)+'%','Поворот '+r.azimuth.toFixed(1)+'°   Подъём '+r.elevation.toFixed(1)+'°',
   'Крыша '+r.roof.toFixed(2)+' м²   Корпус '+r.body.toFixed(2)+' м²');
  for(const b of r.blocks.slice(1))text.push('Из них крыло '+b.id+' · '+b.roof.toFixed(2)+' и '+b.body.toFixed(2)+' м²');
 }
 if(r?.search){
  const {candidates,constant,error}=r.search;
  text.push('Подъём '+h.c.rise+' м · отклонение '+(100*error).toFixed(2)+' п. п.',
   'Допустимо '+candidates.filter(v=>!v.reason).length+' из '+candidates.length);
  if(constant)text.push('Доля одинакова для всех допустимых высот. Попробуйте другой ракурс.');
 }
 if(s)text.push('Уклоны слева и справа от карнизов к коньку',s.sides.map(p=>p.lower.toFixed(1)+'°'+(s.folded?' → '+p.upper.toFixed(1)+'°':'')).join('   /   '));
 el('roofStats').textContent=text.join('\n');
}
function showSite(h){
 const r=h.metrics.approach;
 el('saveSite').disabled=el('noSite').disabled=!r;
 el('sitePlot').innerHTML=r?approachImage(h):'';
 el('siteStats').textContent='';
 if(!r)return;
 el('siteBox').open=true;
 const {site:s,stairs:t}=r;
 for(const [key,value] of Object.entries({Depth:s.depth,Opening:s.gateWidth,Gate:s.gate,Eye:s.eye,Width:s.width,Mode:s.mode,Blocks:JSON.stringify(s.obstacles)})){
  el('site'+key).value=value;
 }
 const m=x=>x.toFixed(2)+' м';
 el('siteStats').textContent=[
  'Путь '+m(r.length)+' · напрямую '+m(r.direct)+' · ×'+r.ratio.toFixed(2),
  'Смещение калитки от двери '+m(r.gateOffset),
  ...(r.crossing===s.gate?[]:['Старт смещён от центра на '+m(r.crossing-s.gate),'Из центра калитки видно '+(r.gateVisible*100).toFixed(1)+'%']),
  'Повороты · '+(r.turns.map(t=>t.toFixed(1)+'°').join(' → ')||'нет'),
  'До лестницы '+r.stairAngle.toFixed(1)+'° · у двери '+r.doorAngle.toFixed(1)+'°',
  'Подъём '+m(h.c.base)+' · '+t.risers+' × '+Math.round(t.rise*1000)+' мм',
  'Со старта видно '+(r.visible*100).toFixed(1)+'% точек двери',
  ...r.candidates.map(c=>(c.mode==='short'?'Кратчайший':'Прямоугольный')+' · '+(c.reason??m(c.length)))
 ].join('\n');
}
function readShade(){
 const num=k=>el('s'+k).valueAsNumber;
 const list=k=>el('s'+k).value.split(',').map(p=>p.trim()?Number(p):NaN);
 const s={latitude:num('Lat'),longitude:num('Lon'),utc:num('Utc'),front:num('Front'),day:num('Day'),
  step:num('Step'),wall:num('Wall')-1,deck:num('Deck')-1,part:el('sPart').value,hours:list('Hours')};
 if(el('sSeat').value.trim()){
  const a=list('Seat');
  if(a.length!==5)throw Error('Тень · зона задаётся пятью числами');
  const [deck,from,to,near,far]=a;
  s.seat={deck:deck-1,from,to,near,far};
 }
 return s;
}
function showShade(h){
 const r=h.metrics.shade,s=h.c.sunStudy??{...lib.shadeExample.sunStudy,part:'none',seat:null};
 const z=s.seat;
 for(const [k,v] of Object.entries({Lat:s.latitude,Lon:s.longitude,Utc:s.utc,Day:s.day,Step:s.step,Front:s.front,
  Wall:s.wall+1,Deck:s.deck+1,Part:s.part,Hours:s.hours.join(', '),Seat:z?[z.deck+1,z.from,z.to,z.near,z.far].join(', '):''}))
  el('s'+k).value=v;
 el('sList').textContent=h.decks.map(d=>'№'+(d.id+1)+' · стена '+(d.wall+1)+', этаж '+d.floor+(d.cover?', с навесом':'')).join(' / ');
 el('shadeHead').hidden=el('shadeLegend').hidden=el('noShade').disabled=!r;
 if(!r){sun.position.set(-14,21,11);sun.intensity=2.25;paint();return}
 el('shadeBox').open=true;
 const select=el('shadeHour'),prev=select.selectedOptions[0]?.text;
 select.replaceChildren(...s.hours.map((v,i)=>new Option(v+' ч',i)));
 const i=s.hours.findIndex(t=>t+' ч'===prev);
 select.value=i>=0?i:Math.floor(s.hours.length/2);
 renderHour(h);
}
function renderHour(h){
 const i=+el('shadeHour').value,t=h.metrics.shade.hours[i],s=h.c.sunStudy;
 const pct=v=>v===null?'—':(100*v).toFixed(1)+'%';
 const amounts=v=>v.state==='empty'?'нет площади':v.state==='night'?'ночь':v.state==='back'?'за стеной':
  pct(v.shade)+(s.part==='none'?'':' / '+pct(v.without));
 el('shadePlot').innerHTML=shadeImage(h,i);
 el('shadeStats').textContent=[
  'Солнце · высота '+t.altitude.toFixed(1)+'° · азимут '+t.azimuth.toFixed(1)+'°',
  s.part==='none'?'В тени':'В тени · с элементом / без него',
  'Окна · '+amounts(t.glass),'Все выходы · '+amounts(t.exit),
  ...(t.detachedExit?['В том числе дверь снятого балкона · '+amounts(t.detachedExit)]:[]),
  'Площадка №'+(s.deck+1)+' · '+amounts(t.decks[s.deck]),
  ...(t.seat?['Зона настила · '+amounts(t.seat)]:[])
 ].join('\n');
 sun.position.set(...t.dir.map(v=>v*40));sun.intensity=t.altitude>0?2.25:0;
 paint();
}
el('sightExample').onclick=()=>{
 angle=.7;lift=.44;zoom=1;el('zoom').textContent='Ближе';update(lib.sightExample);
};
el('saveAxes').onclick=()=>download(sightImage(current),'axes.svg','image/svg+xml');
el('noAxes').onclick=()=>{briefInput.sightlines=null;briefInput.lightGoal=null;briefInput.daylight=null;update(read())};
el('applyAxes').onclick=()=>{
 try{
  briefInput.sightlines={...briefInput.sightlines,floor:el('axisFloor').valueAsNumber,
   tolerance:el('axisTol').valueAsNumber/1000,goal:el('axisGoal').value,partitions:JSON.parse(el('axisWalls').value)};
  update(read());
 }catch(e){cancel(e)}
};
function showAxes(h){
 const r=h.metrics.sightlines,s=h.c.sightlines;
 el('axisFloor').value=s?.floor??1;el('axisTol').value=(s?.tolerance??h.r.axisTolerance)*1000;
 el('axisGoal').value=s?.goal??'observe';
 el('axisWalls').value=JSON.stringify(s?.partitions??null);
 el('saveAxes').disabled=!r;
 el('axisPlan').innerHTML=r?sightImage(h):'';
 el('axisStats').textContent='';
 if(!r)return;
 el('axisBox').open=true;
 const status={clear:'свободно',height:'нет общей высоты',outside:'выход за контур',wall:'перегородка',joint:'стык крыла',unknown:'план неизвестен'};
 el('axisStats').textContent=['Пар внутри контура · '+r.total+' · вне контура · '+r.outside,'На одной оси · '+r.aligned,
  r.known?'Свободно в плане · '+r.planClear+' · с учётом высоты · '+r.clear:'Перегородки неизвестны',
  ...r.pairs.filter(p=>p.a).map(p=>'Стены '+p.walls.map(i=>i+1).join(' ↔ ')+' · '+status[p.status]+
   (p.interval?' · '+p.interval.map(n=>n.toFixed(2)).join('…')+' м':''))].join('\n');
}
el('plotExample').onclick=()=>{
 angle=.75;lift=.54;zoom=1;el('zoom').textContent='Ближе';update(lib.plotExample);
};
el('savePlot').onclick=()=>download(plotImage(current),'plot.svg','image/svg+xml');
el('noPlot').onclick=()=>{briefInput.neighbours=[];briefInput.plot=null;update(read())};
function streetNumbers(streets,delta){
 if(!streets||typeof streets!=='object'||Array.isArray(streets))throw Error('Проверьте список улиц');
 return Object.fromEntries(Object.entries(streets).map(([k,ids])=>{
  if(!Array.isArray(ids)||!ids.every(Number.isInteger))throw Error('Нужны целые номера стен');
  return [k,ids.map(i=>i+delta)];
 }));
}
el('applyPlot').onclick=()=>{
 try{
  const north=el('plotNorth');
  const bounds=JSON.parse('['+el('plotBounds').value+']');
  const streets=streetNumbers(JSON.parse(el('plotStreets').value),-1);
  briefInput.plot={front:north.value===''?null:north.valueAsNumber,bounds,streets,density:JSON.parse(el('plotDensity').value)};
  update(read());
 }catch(e){cancel(e)}
};
function showPlot(h){
 const r=h.metrics.plot,p=h.c.plot??{front:h.c.sunStudy?.front??null,streets:{front:[0]},
  bounds:[h.extent.left-3,-(h.c.site?.depth??8),h.extent.right+3,h.extent.depth+3]};
 el('plotNorth').value=p.front??'';
 el('plotBounds').value=p.bounds.join(', ');
 el('plotStreets').value=JSON.stringify(streetNumbers(p.streets,1));
 el('plotDensity').value=JSON.stringify(p.density??{});
 el('savePlot').disabled=!r;
 el('plotMap').innerHTML=r?plotImage(h):'';
 const table=el('plotTable');
 streetReport(null);
 table.replaceChildren();el('plotStats').textContent='';
 if(!r)return;
 el('plotBox').open=true;
 const names={front:'Передняя улица',right:'Правая улица',rear:'Задняя улица',left:'Левая улица',unknown:'Без севера'};
 streetReport(h.metrics.streetRooms,names);
 const fmt=v=>v===null?'—':v.toFixed(2),pct=v=>v===null?'—':(100*v).toFixed(1)+'%';
 for(const [k,d] of [...Object.entries(r.streets),['Все уличные',r.public],['Остальные',r.other],...Object.entries(r.sectors)]){
  if(!d.ids.length)continue;
  const row=table.insertRow();
  for(const v of [names[k]??k,d.ids.length,d.windows,fmt(d.perMetre),fmt(d.medianArea),pct(d.openShare),pct(d.glassShare)])row.insertCell().textContent=v;
 }
 el('plotStats').textContent=Object.entries(r.streets).map(([k,d])=>names[k]+' · '+'окон '+d.windows+', проёмы '+pct(d.openShare)).join('\n');
}
el('operableExample').onclick=()=>update(lib.operableExample);
el('noOp').onclick=()=>{briefInput.operable=null;update(read())};
el('applyOp').onclick=()=>{
 const rooms=Object.fromEntries([...el('opExceptions').querySelectorAll('select')].filter(s=>s.value).map(s=>[s.dataset.room,s.value]));
 briefInput.operable={...briefInput.operable,preset:el('opMode').value,rooms};
 update(read());
};
function showOperable(h){
 const p=h.c.operable,r=h.metrics.operable,mode=el('opMode'),list=el('operableList'),box=el('opExceptions');
 mode.value=p?.preset??'unknown';
 box.replaceChildren();list.replaceChildren();el('opNote').textContent='';
 for(const {id} of h.metrics.rooms??[]){
  if(!id)continue;
  const label=document.createElement('label'),select=mode.cloneNode(true);
  select.removeAttribute('id');select.dataset.room=id;
  select.add(new Option('Как в доме',''),0);
  select.value=p?.rooms&&Object.hasOwn(p.rooms,id)?p.rooms[id]:'';
  label.append(id,select);box.append(label);
 }
 if(!r)return;
 el('operableBox').open=true;
 for(const [i,row] of [...r.rooms,r].entries()){
  const tr=list.insertRow();
  tr.insertCell().textContent=i===r.rooms.length?'Дом целиком':row.id??'Зона '+(i+1);
  for(const key of ['windowArea','glassArea','openableArea','exitGlass']){
   tr.insertCell().textContent=row[key]===null?'Нет данных':row[key].toFixed(2);
  }
 }
 el('opNote').textContent='Пар комнат с обратным порядком по площади проёмов и открыванию — '+r.inversions+
  '. Не хватает данных для пар — '+r.unknownPairs+'. Явных настроек окон в JSON — '+(p.windows?.length??0)+'. Они имеют приоритет.';
}
el('viewExample').onclick=()=>update(lib.viewExample);
el('saveView').onclick=()=>download(viewImage(current),'views.svg','image/svg+xml');
el('noView').onclick=()=>{briefInput.viewStudy=null;update(read())};
el('applyView').onclick=()=>{
 try{
  const eye=JSON.parse('['+el('viewEye').value+']');
  briefInput.viewStudy={...briefInput.viewStudy,eye,curtain:el('blind').valueAsNumber/100};
  update(read());
 }catch(e){failure(e)}
};
function showViews(h){
 const v=h.c.viewStudy,r=h.metrics.views;
 showScreens(h);
 el('viewMap').innerHTML=r?viewImage(h):'';
 el('viewStats').textContent='';
 el('saveView').disabled=el('applyView').disabled=!r;
 el('blind').value=(v?.curtain??0)*100;
 el('viewEye').value=v?.eye.join(', ')??'';
 if(!r)return;
 el('viewBox').open=true;
 const {street:s,deck:d}=r;
 const lines=['Стена '+(r.wall+1)+' · этаж '+r.floor];
 if(s.total)lines.push('Видно снаружи · '+(s.unknown?'план неизвестен':s.clear+' из '+s.total+' точек'));
 if(d){
  lines.push('Видимая часть настила · '+(d.area===null?'план неизвестен':d.area.toFixed(2)+' м²'));
  if(d.area!==null)lines.push('Через окна · '+d.windowArea.toFixed(2)+' м², через дверь · '+d.exitArea.toFixed(2)+' м²');
  lines.push('Дверь · '+d.door.width.toFixed(2)+' м, порог · '+d.threshold.toFixed(2)+' м');
 }
 el('viewStats').textContent=lines.join('\n');
}
el('screenExample').onclick=()=>update(lib.screenExample);
el('noScreens').onclick=()=>{briefInput.screens=[];update(read())};
el('applyScreens').onclick=()=>{
 try{
  briefInput.screens=JSON.parse(el('screenInput').value);
  update(read());
 }catch(e){cancel(e)}
};
function showScreens(h){
 const info=el('screenInfo');
 el("screenDemo").hidden=!(h.c.viewStudy?.deck===0&&h.c.viewStudy?.seat&&JSON.stringify(h.c.keep)===JSON.stringify(lib.screenExample.keep)&&h.c.span===6&&h.c.projection===3&&h.terrace);
 el('screenInput').value=JSON.stringify(h.c.screens);
 const names={attached:'Примыкание',extension:'Продолжение стены',free:'Отдельный экран'};
 const lines=(h.metrics.screens??[]).map(s=>names[s.kind]+' · площадка '+s.deck+
  (s.side==='left'?' слева':' справа')+' · '+s.length.toFixed(2)+' м · '+(100*s.ratio).toFixed(1)+'% глубины');
 const seat=h.metrics.views?.seat;
 if(seat)lines.push('Оранжевая точка на настиле видна из '+seat.clear+' позиций из '+seat.rays.length+
  '. При снятии всех экранов — из '+seat.without+'. Пунктир показывает линии взгляда.');
 if(lines.length)el('viewBox').open=true;
 info.textContent=lines.join('\n');
}
for(const [id,near,height] of [['panelWall',0,1.9],['panelFree',.5,1.9],['panelLow',0,.8]]){
 el(id).onclick=()=>{
  const base=lib.screenExample.screens[0];
  briefInput.screens=[{...base,height,near,far:near+base.far}];
  update(read());
 };
}
function boundaryDemo(u,even,reset=false){
 if(locked)return;
 const c=structuredClone(reset?lib.boundaryExample:current.c);
 c.rooms[0].to=c.rooms[1].from=u;
 const row=c.keep.find(k=>k.wall===2).openings;
 for(const [i,o] of row.entries())o.u=even?1+2*i:lib.boundaryExample.keep[0].openings[i].u;
 el('boundaryBox').open=true;
 el('boundaryPick').dataset.demo='1';
 angle=3.45;update(c);
}
el('boundaryExample').onclick=()=>boundaryDemo(6,false,true);
el('boundaryReset').onclick=()=>boundaryDemo(6,false);
el('boundaryShift').onclick=()=>boundaryDemo(4,false);
el('boundaryEven').onclick=()=>boundaryDemo(6,true);
function showBoundaries(h){
 const pick=el('boundaryPick'),list=h.metrics.boundaries.flat(),old=pick.value;
 const names={main:'Корпус',end:'Торец крыла',flank:'Бок крыла'};
 const labels={room:'Между комнатами',zone:'Между зонами',inside:'Внутри зоны',unknown:'Нет разметки'};
 const demo=pick.dataset.demo==='1';
 delete pick.dataset.demo;
 const source=h.c.keep?.find(k=>k.wall===2);
 el('boundaryDemo').hidden=!!locked||source?.openings.length!==5||h.c.rooms.length!==2||
  !lib.boundaryExample.rooms.every((r,i)=>h.c.rooms[i].id===r.id&&h.c.rooms[i].wall===2&&h.c.rooms[i].floor===1);
 el('boundaryBox').hidden=false;el('saveBoundary').disabled=false;
 pick.replaceChildren();
 const key=r=>[r.floor,r.wall,r.from].join('/');
 for(const r of list){
  pick.add(new Option('Этаж '+r.floor+' · '+names[r.face]+' '+(r.wall+1)+' · '+r.from.toFixed(1)+'–'+r.to.toFixed(1)+' м',key(r)));
 }
 if(demo)pick.value='1/2/0';
 else if(list.some(r=>key(r)===old))pick.value=old;
 const corner=(side,c)=>side+' · '+c.angle.toFixed(1)+'°'+(c.joint?' · перепад кровли '+c.eavesDelta.toFixed(2)+' м':'')+
  (c.stepDelta===null?'':' · шаг '+c.stepBefore.toFixed(2)+' → '+c.stepAfter.toFixed(2)+' м');
 pick.onchange=()=>{
  const r=list[pick.selectedIndex]??list[0],svg=boundaryImage(h,r);
  el('saveBoundary').onclick=()=>download(svg,'boundary.svg','image/svg+xml');
  el('boundaryMap').innerHTML=svg;
  const lines=[corner('Начало',r.left),corner('Конец',r.right)];
  for(const w of r.windows)lines.push('Ось '+w.u.toFixed(2)+' · ширина '+w.width.toFixed(2)+' · до края '+w.edge.toFixed(2)+' м');
  el('cornerInfo').textContent=lines.join('\n');
  const table=el('boundaryRows');table.replaceChildren();
  for(const s of r.steps){
   const tr=table.insertRow();
   for(const v of [s.a.toFixed(2)+'–'+s.b.toFixed(2),labels[s.kind],s.step.toFixed(2),s.pier.toFixed(2),s.excess===null?'—':s.excess.toFixed(2)])tr.insertCell().textContent=v;
  }
 };
 pick.onchange();
}
el('spacingExample').onclick=()=>{angle=3.45;update(lib.spacingExample)};
el('clearSpace').onclick=()=>{briefInput.spacing=null;update(read())};
el('compareSpace').onclick=()=>{
 const wall=el('spaceWall').valueAsNumber-1,floor=el('spaceFloor').valueAsNumber;
 const old=briefInput.spacing;
 briefInput.spacing={...(old?.wall===wall&&old.floor===floor?old:{}),wall,floor,mode:'compare'};
 update(read());
};
function showSpacing(h){
 const r=h.metrics.spacing,out=el('spaceResult'),table=el('spaceRows');
 out.replaceChildren();table.replaceChildren();
 el('spaceWall').value=(r?.index??0)+1;
 el('spaceFloor').value=r?.floor??1;
 if(!r)return;
 el('spacingBox').open=true;
 const {floor,index:wall}=r,w=h.walls[wall],zones=h.c.rooms.filter(z=>z.floor===floor&&z.wall===wall);
 const wins=w.openings.filter(o=>o.kind==='window'&&Math.floor(o.b/h.c.level)===floor-1).sort((a,b)=>a.u-b.u);
 const names={original:'Исходная',wall:'По стене',rooms:'По зонам'},inks=['#68798e','#185b58','#b04721'];
 let svg='<svg viewBox="0 0 100 19" style="width:100%;max-height:180px">';
 for(const z of zones)for(const u of [z.from,z.to])svg+='<path d="M'+(21+78*u/w.length)+' 0v19" stroke="#bab1a8" stroke-width=".25"/>';
 for(const [i,key] of Object.keys(names).entries()){
  const entry=r[key],tr=table.insertRow(),cell=tr.insertCell();
  cell.textContent=names[key];cell.style.color=inks[i];
  const y=3+i*6;
  svg+='<text x="0" y="'+(y+.75)+'" fill="'+inks[i]+'" font-size="2.4">'+names[key]+'</text>';
  if(entry.rejection){
   const note=tr.insertCell();note.colSpan=5;note.textContent=entry.rejection;continue;
  }
  entry.axes.forEach((u,k)=>{
   const width=wins[k].width;
   svg+='<rect x="'+(21+78*(u-width/2)/w.length)+'" y="'+(y-1.6)+'" width="'+(78*width/w.length)+'" height="3.2" fill="'+inks[i]+'"/>';
  });
  const steps=entry.grids?.map(g=>g.pitch===null?'одиночное':g.pitch.toFixed(2)+(g.locked?' (фикс.)':'')).join(' / ');
  for(const a of [entry.shift.mae?.toFixed(3),entry.below?.unpaired,entry.above?.unpaired,steps])tr.insertCell().textContent=a??'—';
  const btn=document.createElement('button'),mode=key==='original'?'compare':key;
  btn.disabled=r.selected==='locked'||mode===r.selected;
  btn.textContent=r.selected==='locked'?'Закреплено':btn.disabled?'На доме':'Применить';
  btn.onclick=()=>{briefInput.spacing={...briefInput.spacing,mode};update(read())};
  tr.insertCell().append(btn);
 }
 out.innerHTML=svg+'</svg>';
}
el('lightExample').onclick=()=>{roleRestore=undefined;update(lib.lightExample)};
el('calcLight').onclick=()=>readLight(false);
el('fitLight').onclick=()=>readLight(true);
function readLight(fit){
 try{
  briefInput.lightGoal=fit?{minimum:JSON.parse(el('lightMin').value),ratios:JSON.parse(el('lightRatios').value)}:null;
  briefInput.daylight={floor:el('lightFloor').valueAsNumber,sky:el('lightSky').value,
   step:el('lightStep').valueAsNumber/100,outdoor:el('lightOutdoor').valueAsNumber,
   transmission:el('lightThrough').valueAsNumber/100,points:JSON.parse(el('lightPoints').value)};
  update(read());
 }catch(e){cancel(e)}
};
el('lightCover').onclick=()=>{briefInput.lightGoal=null;el('canopy').checked=!el('canopy').checked;update(read())};
el('clearLight').onclick=()=>{briefInput.lightGoal=null;briefInput.daylight=null;update(read())};
el('saveLight').onclick=()=>download(sightImage(current,true),'light.svg','image/svg+xml');
function showLight(h){
 const r=h.metrics.daylight,v=r??lib.lightExample.daylight;
 el('lightMap').innerHTML=r?sightImage(h,true):'';
 el('saveLight').disabled=!r;
 el('lightCover').hidden=!r||!h.c.fixed||h.balcony;
 el('lightCover').textContent=h.c.canopy?'Убрать навес':'Добавить навес';
 for(const [key,value] of Object.entries({Floor:v.floor,Sky:v.sky,Outdoor:v.outdoor,Through:v.transmission*100,Step:v.step*100}))
  el('light'+key).value=value;
 el('lightPoints').value=JSON.stringify(v.points.map(({id,x,y,height})=>({id,x,y,height})));
 el('lightSummary').textContent='';
 el('coverSearch').hidden=!r||!h.c.fixed||!h.decks.some(d=>d.cover);
 el('coverResult').textContent='';
 if(!r)return;
 const defaults=Object.fromEntries(r.points.map(p=>[p.id,Math.floor(p.lux)]));
 const example=r.points.map(p=>p.id).join('/')==='Кухня/Центр/Гостиная';
 el('lightMin').value=JSON.stringify(h.c.lightGoal?.minimum??(example?{'Кухня':125,'Центр':10,'Гостиная':20}:defaults));
 el('lightRatios').value=JSON.stringify(h.c.lightGoal?.ratios??[.2,.4,.6,.8,1]);
 if(r.search)el('coverResult').textContent=r.search.candidates.map(t=>Math.round(t.ratio*100)+' % · '+
  (t.reason??(t.passed?(h.c.coverRatio===t.ratio?'применён':'допустим'):'не хватает '+t.shortfall.toFixed(1)+' лк'))).join('\n');
 el('lightBox').open=true;
 el('lightSummary').textContent=r.points.map((p,i)=>(i+1)+' · '+p.id+' · '+p.lux.toFixed(1)+' лк\n'+
  'Окна '+p.windowLux.toFixed(1)+' · выходы '+p.exitLux.toFixed(1)+' · '+(100*p.ratio).toFixed(2)+' % от наружной').join('\n\n');
}
const notchKeys=['left','right','backLeft','backRight','depth'];
const notchInput=k=>el('notch'+k[0].toUpperCase()+k.slice(1));
for(const btn of el('notchExamples').querySelectorAll('button'))btn.onclick=()=>{
 if(locked)return;
 angle=3.55;lift=.61;update({...lib.recessExample,...lib.recessVariants[btn.dataset.pocket]});
};
el('recessExample').onclick=()=>{
 angle=3.55;lift=.61;el('notchBox').open=true;update(lib.recessExample);
};
el('applyNotch').onclick=()=>{
 briefInput.recess=Object.fromEntries(notchKeys.map(k=>[k,notchInput(k).valueAsNumber]));
 update(read());
};
el('clearNotch').onclick=()=>{briefInput.recess=null;update(read())};
el('saveNotch').onclick=()=>download(recessImage(current,Number(el('notchFloor').value)),'recess.svg','image/svg+xml');
function showNotch(h){
 const {c}=h,box=el('notchShape'),pick=el('notchFloor');
 box.hidden=!!c.points||c.plan!=='court';
 const r=c.recess??{left:c.width*.3,right:c.width*.7,depth:c.depth*.54};
 for(const k of notchKeys)notchInput(k).value=+(r[k]??r[k.slice(4).toLowerCase()]).toFixed(8);
 const prior=pick.value;
 pick.replaceChildren(...h.storeys.map(s=>new Option(s.floor,s.floor)));
 if(prior&&Number(prior)<=c.floors)pick.value=prior;
 el('saveNotch').disabled=false;
 pick.onchange=()=>{
  const floor=Number(pick.value),items=h.metrics.recesses[floor-1].items;
  el('notchMap').innerHTML=recessImage(h,floor);
  const title={corner:'Угловой участок',recess:'Вырез между стенами',complex:'Сложный контур'};
  el('notchSummary').textContent=items.map((p,i)=>(i+1)+' · '+title[p.kind]+
   '\nУстье '+p.mouth.toFixed(2)+' м · глубина '+p.depth.toFixed(2)+' м'+
   '\nПлощадь '+p.area.toFixed(2)+' м² · накрыто '+p.covered.toFixed(2)+' м² ('+(100*p.share).toFixed(1)+' %)'+
   '\nДверей '+p.doors.length+' · переходов '+p.crossings.length).join('\n\n')||'На этом этаже контур выпуклый.';
 };
 pick.onchange();
}
let neighbourDemo=false;
el('neighbourExample').onclick=()=>{
 roleRestore=undefined;angle=1.2;lift=.61;el('neighbourBox').open=true;
 neighbourDemo=true;
 el('neighbourGap').value=4;el('neighbourTop').value=6;el('neighbourFloor').value='1';
 update(lib.neighbourExample);
};
el('applyNeighbour').onclick=()=>{
 const y=8+el('neighbourGap').valueAsNumber,top=el('neighbourTop').valueAsNumber;
 const floor=Number(el('neighbourFloor').value),c=lib.neighbourExample;
 update({...c,neighbours:[{id:'A',bounds:[0,y,12,y+6],top}],
  daylight:{...c.daylight,floor},sightlines:{...c.sightlines,floor}});
};
el('removeNeighbours').onclick=()=>{briefInput.neighbours=[];update(read())};
el('saveNeighbours').onclick=()=>download(plotImage(current),'neighbours.svg','image/svg+xml');
function showNeighbours(h){
 const r=h?.metrics.neighbours,light=h?.metrics.daylight;
 const demo=neighbourDemo&&JSON.stringify(h?.c.fixed)===JSON.stringify(lib.neighbourExample.fixed);
 el('neighbourDemo').hidden=!demo;
 el('removeNeighbours').disabled=!r;
 el('saveNeighbours').disabled=!h?.c.plot;
 el('neighbourMap').innerHTML=h?.c.plot?plotImage(h):'';
 const lines=[];
 if(light){
  lines.push('Прямой свет неба · этаж '+light.floor+(r?'\nС соседом / без соседей':''));
  light.points.forEach((p,i)=>lines.push(p.id+'   '+p.lux.toFixed(1)+(r?' / '+r.without.points[i].lux.toFixed(1):'')+' лк'));
 }
 if(r){
  lines.push('',...r.volumes.map((v,i)=>(i+1)+' · '+v.id+'   верх '+v.top+' м'));
  for(const w of r.windows)if(w.first)lines.push('Этаж '+w.floor+' · '+(w.room??'стена '+(w.wall+1))+' → '+w.first.id+
   '   '+w.first.distance.toFixed(1)+' м   '+w.first.angle.toFixed(1)+'°'+(w.own?' · за своим корпусом':''));
 }
 el('neighbourSummary').textContent=lines.join('\n');
}

function joinDemo(key){
 const base=geometryOnly(lib,lib.wingExample);
 const sightlines={floor:1,tolerance:.1,partitions:key==='unknown'?null:[]};
 if(key!=='unknown')sightlines.joins=[{wall:1,doors:lib.joinExamples[key]}];
 roleRestore=undefined;
 el('joinBox').open=true;angle=1.6;lift=.82;
 update({...lib.wingExample,fixed:base.walls.map(w=>w.openings),sightlines});
}
el('joinExample').onclick=()=>joinDemo('one');
for(const btn of document.querySelectorAll('[data-join]'))btn.onclick=()=>joinDemo(btn.dataset.join);
el('saveJoin').onclick=()=>download(joinImage(current),'wing-links.svg','image/svg+xml');
function showJoins(h){
 const report=h?.metrics.wingLinks,ready=report&&h.metrics.sightlines?.parts.some(p=>p.wall!==null);
 el('joinMap').innerHTML=ready?joinImage(h):'';
 el('saveJoin').disabled=!ready;
 el('joinControls').hidden=!ready||JSON.stringify(h.c.wings)!==JSON.stringify(lib.wingExample.wings);
 el('joinSummary').textContent=report?joinText(report):'';
}

el('ridgeExample').onclick=()=>{
 const base=generate(lib,lib.pedimentExample);
 roleRestore=undefined;angle=3.65;lift=.44;el('ridgeBox').open=true;
 update({...base.c,fixed:base.walls.map(w=>w.openings),ridgeLock:{wall:2,anchor:'wall'}});
};
el('releaseRidge').onclick=()=>{briefInput.ridgeLock=null;update(read())};
el('applyRidge').onclick=()=>{
 const key=el('ridgeAnchor').value,[anchor,index]=key.split('/');
 if(!anchor)return;
 briefInput.ridgeLock={wall:Number(el('ridgeWall').value),anchor,...(index===undefined?{}:{index:Number(index)})};
 update(read());
};
el('saveRidge').onclick=()=>download(ridgeImage(current,Number(el('ridgeWall').value)),'pediment.svg','image/svg+xml');
function showRidge(h){
 const pick=el('ridgeWall'),anchor=el('ridgeAnchor'),lock=h?.c.ridgeLock;
 const old=pick.value;
 pick.replaceChildren();anchor.replaceChildren();
 el('ridgeMap').replaceChildren();el('ridgeReport').textContent='';
 el('releaseRidge').disabled=!briefInput.ridgeLock;
 for(const w of h?.walls??[])if(h.composition.walls[w.index].gable){
  pick.add(new Option('Стена '+(w.index+1)+(w.block?' · крыло':''),w.index));
 }
 el('saveRidge').disabled=el('applyRidge').disabled=!pick.value;
 if(!pick.value)return;
 const key=lock?String(lock.wall):old;
 if([...pick.options].some(o=>o.value===key))pick.value=key;
 pick.onchange=()=>{
  const wall=Number(pick.value),w=h.walls[wall],g=h.composition.walls[wall].gable;
  anchor.replaceChildren();
  const lines=['Конёк   '+g.u.toFixed(2)+' м'];
  const add=(name,u,k)=>{
   const delta=u-g.u;
   lines.push(name+'   '+u.toFixed(2)+' м    Δ '+delta.toFixed(2)+' м   ('+(100*delta/w.length).toFixed(1)+' % ширины)');
   if(!w.block)anchor.add(new Option(name,k));
  };
  add('Середина стены',w.length/2,'wall');
  if(w.join)add('Ось крыла',(w.join.from+w.join.to)/2,'wing');
  actualDoors(w,h.c.level).forEach((o,i)=>add('Дверь '+(i+1)+' · этаж '+(1+Math.floor(o.b/h.c.level)),o.u,'door/'+i));
  if(lock?.wall===wall)anchor.value=lock.anchor==='door'?'door/'+(lock.index??0):lock.anchor;
  el('applyRidge').disabled=!!w.block;
  if(w.block)lines.push('Крыло имеет собственный конёк.');
  el('ridgeReport').textContent=lines.join('\n');
  el('ridgeMap').innerHTML=ridgeImage(h,wall);
 };
 pick.onchange();
}

const bayInputs={};
for(const [k,name] of Object.entries({left:'Основание слева',right:'Справа',faceLeft:'Торец слева',faceRight:'Справа',depth:'Глубина'})){
 const input=document.createElement('input'),label=document.createElement('label');
 input.type='number';input.step='.1';input.id='bay'+k;input.min='0';
 bayInputs[k]=input;label.append(name,input);el('bayControls').append(label);
}
for(const [key,c] of [['overWing',lib.projectionExample],['bayExample',lib.bayExample]]){
 el(key).onclick=()=>{roleRestore=undefined;angle=3.72;lift=.54;el('projectionBox').open=true;update(c)};
}
el('setBay').onclick=()=>{
 briefInput.bay=Object.fromEntries(Object.entries(bayInputs).map(([k,input])=>[k,input.valueAsNumber]));
 update(read());
};
el('saveProjection').onclick=()=>download(projectionImage(current,Number(el('projectionFloor').value)),'projection.svg','image/svg+xml');
function showProjection(h){
 const pick=el('projectionFloor'),map=el('projectionMap'),info=el('projectionInfo'),c=h?.c;
 map.replaceChildren();info.textContent='';pick.replaceChildren();
 el('saveProjection').disabled=!h;
 if(!h)return;
 el('bayShape').hidden=c.plan!=='bay'||!!c.points;
 const b=c.bay??{left:.27*c.width,right:.73*c.width,faceLeft:.39*c.width,faceRight:.61*c.width,depth:.28*c.depth};
 for(const [k,input] of Object.entries(bayInputs))input.value=+(b[k]??b[k==='faceLeft'?'left':'right']).toFixed(6);
 pick.add(new Option('Все уровни',0));
 for(const st of h.storeys)pick.add(new Option('Этаж '+st.floor,st.floor));
 pick.onchange=()=>{
  const floor=Number(pick.value),r=h.metrics.projection;
  map.innerHTML=projectionImage(h,floor);
  const items=[];
  for(const p of r.protrusions)if(!floor||p.floors.includes(floor))
   items.push((p.kind==='bay'?'Эркер':'Крыло '+p.block)+' · '+p.area.toFixed(2)+' м² · этажи '+p.floors.join(', '));
  for(const b of r.balconies)if(!floor||b.floor===floor)items.push('Балкон '+b.id+' · этаж '+b.floor+' · '+b.area.toFixed(2)+' м²');
  if(!floor)for(const pair of r.pairs){
   const {plan,elevation,slabClearance:gap}=pair;
   items.push('По нормали к стене балкона · общая ширина '+elevation.width.toFixed(2)+' м · '+(elevation.overlap?'высоты пересекаются':'без наложения'));
   const name=pair.protrusion==='bay'?'Эркер':'Крыло '+pair.protrusion.slice(5);
   items.push('',name+' и балкон '+pair.balcony,plan.overlap?'Наложение в плане '+plan.area.toFixed(2)+' м²\nЗазор до низа плиты '+gap.toFixed(2)+' м':
    plan.touch?'Касание в плане':'Расстояние в плане '+plan.distance.toFixed(2)+' м');
  }
  info.textContent=items.join('\n')||'На этом уровне нет выступов и балконов.';
 };
 pick.onchange();
}

el('streetExample').onclick=()=>{roleRestore=undefined;el('streetPick').replaceChildren();update(lib.streetExample)};
function streetReport(streets,names){
 const pick=el('streetPick'),report=el('streetReport'),previous=pick.value;
 pick.replaceChildren();report.textContent='';pick.hidden=true;
 if(!streets)return;
 for(const k of Object.keys(streets))pick.add(new Option(names[k],k));
 pick.value=streets[previous]?previous:Object.keys(streets).find(k=>k!=='front')??'front';
 pick.hidden=false;
 pick.onchange=()=>{
  const r=streets[pick.value];
  if(!r.applicable){report.textContent=r.reason;return}
  const lines=['Передняя улица / выбранная улица · число окон, прочерк — нет стены'];
  for(const a of r.rooms){
   const use=a.uses.map(k=>lib.layout.uses[k].name??k).join(', ');
   lines.push(a.id+' · '+use+' · этаж '+a.floor+' · '+(a.entry?a.entryWindows:'—')+' / '+(a.street?a.streetWindows:'—')+(a.corner?' · обе улицы':''));
  }
  lines.push('Окна рядом с входом · первый этаж, просвет между краями');
  if(!r.proximity.windows?.length)lines.push('Нет окон рядом с входом');
  for(const w of r.proximity.windows??[])lines.push((w.id??'Без комнаты')+' · '+(w.u<r.proximity.entry.u?'слева':'справа')+' · '+w.gap.toFixed(2)+' м');
  report.textContent=lines.join('\n');
 };
 pick.onchange();
}
el('balanceExample').onclick=()=>{roleRestore=undefined;el('finishBox').open=true;update(lib.balanceExample)};
el('balanceFit').onclick=()=>{
 for(const k of goals)el('goal'+k).value='';
 briefInput.balanceGoal={wall:+el('balanceWall').value,offset:el('balanceTarget').valueAsNumber/100,minContrast:el('balanceMin').valueAsNumber};
 update(read());
};
el('dropBalance').onclick=el('balanceClear').onclick=()=>{briefInput.balanceGoal=null;update(read())};
function showBalance(h){
 const pick=el('balanceWall'),goal=h.c.balanceGoal;
 pick.replaceChildren(...h.walls.map(w=>new Option('Стена '+(w.index+1),w.index)));
 pick.value=goal?.wall??0;
 el('balanceTarget').value=+(100*(goal?.offset??0)).toFixed(6);
 el('balanceMin').value=goal?.minContrast??.05;
 el('balanceExample').disabled=!!h.c.fixed;
 pick.onchange=()=>{
  const i=+pick.value,w=h.walls[i],r=h.metrics.balance.walls[i],a=r.windows.offset,b=r.weighted?.windows;
  const {height,max}=bounds(w),L=w.length;
  const line=(x,dash)=>x==null?'':'<path d="M'+((.5+x)*L)+' '+(-max)+'v'+height+'" stroke="'+(dash?'#087abe':'#c10254')+'" stroke-width=".065" '+(dash?'stroke-dasharray=".2 .1"':'')+'/>';
  el('balanceMap').innerHTML='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 '+(-max-.2)+' '+L+' '+(height+.4)+'"><defs>'+patterns(h)+'</defs>'+wallMarkup(h,w,false)+line(b?.offset,false)+line(a,true)+'</svg>';
  const pct=x=>x==null?'—':(100*x).toFixed(2)+'%';
  const lines=['По площади '+pct(a),'С учётом контраста '+pct(b?.offset),'Минимум ΔL '+(b?.minContrast.toFixed(3)??'—')];
  if(goal){
   const {candidates}=h.metrics.finishes.palette;
   lines.push('Подбор по стене '+(goal.wall+1)+' · исключено тем '+candidates.filter(v=>v.reason).length+' из '+candidates.length);
  }
  el('balanceStats').textContent=lines.join('\n');
 };
 pick.onchange();
}
el('activityExample').onclick=()=>{roleRestore=undefined;update(lib.activityExample)};
el('dropActivity').onclick=()=>{briefInput.activity=null;update(read())};
el('saveActivity').onclick=()=>download(sightImage(current,false,true),'activity.svg','image/svg+xml');
function applyEquipment(swap){
 try{
  const c=JSON.parse(el('equipment').value);
  if(swap){
   const [a,b]=c.items;
   [a.x,a.y,b.x,b.y]=[b.x,b.y,a.x,a.y];
  }
  briefInput.activity={...c,samples:+el('activitySamples').value,tolerance:el('activityTolerance').valueAsNumber};
  update(read());
 }catch(e){cancel(e)}
}
el('applyActivity').onclick=()=>applyEquipment(false);
el('swapItems').onclick=()=>applyEquipment(true);
function showActivity(h){
 const r=h?.metrics.activity,a=h?.c.activity;
 el('activityMap').replaceChildren();el('activityText').textContent='';
 el('saveActivity').disabled=!r;
 if(!h)return;
 el('swapItems').disabled=a?.items.length!==2;
 el('equipment').value=JSON.stringify({floor:a?.floor??1,items:a?.items??[]},null,1);
 el('activitySamples').replaceChildren(...Array.from({length:9},(_,i)=>new Option(2*i+1,2*i+1)));
 el('activitySamples').value=r?.samples??1;
 el('activityTolerance').value=r?.tolerance??.1;
 if(!r)return;
 el('activityBox').open=true;
 el('activityMap').innerHTML=sightImage(h,false,true);
 const title=k=>lib.layout.uses[k]?.name??k;
 const why={plan:'нет плана',blocked:'нет прямой связи',tie:'ничья','no-equipment':'нет оборудования','no-zone':'нет зоны'};
 const lines=a.items.map((v,i)=>(i+1)+' · '+v.id+' · '+title(v.use));
 for(const room of r.rooms){
  lines.push('',room.id+' · этаж '+r.floor+' · окон '+room.windows);
  for(const v of r.windows.filter(w=>w.room===room.id)){
   lines.push('Стена '+(v.wall+1)+' · '+v.u.toFixed(2)+' м · '+title(v.zone)+' → '+(v.reason?why[v.reason]:v.equipmentId+' · '+v.distance.toFixed(2)+' м'));
  }
 }
 el('activityText').textContent=lines.join('\n');
}
let trialCopy=null;
function resetTrial(h){
 trialCopy=null;
 el('trialPair').replaceChildren();el('trialStats').textContent='';
 el('trialSave').disabled=el('trialSvg').disabled=true;
 const pick=el('trialWindow');
 if(h===undefined)return;
 pick.replaceChildren();
 if(h)for(const w of h.walls)w.openings.forEach((o,j)=>{
  if(o.kind==='window')pick.add(new Option('Стена '+(w.index+1)+' · этаж '+(1+Math.floor(o.b/h.c.level))+' · '+o.u.toFixed(2)+' м',w.index+'/'+j));
 });
 el('trialShape').disabled=!pick.options.length;
 el('trialTheme').disabled=!h||!!h.c.paletteTarget||!!h.c.balanceGoal;
 el('trialDemo').disabled=!!h?.c.fixed;
}
function compareTrial(shape){
 resetTrial();
 if(!current)return;
 try{
  const [i,j]=(el('trialWindow').value||'0/'+current.walls[0].openings.findIndex(o=>o.kind==='entry')).split('/').map(Number),h=current,o=h.walls[i].openings[j];
  const options=shape?proportions(h,{wall:i,u:o.u,floor:Math.floor(o.b/h.c.level)+1,
   preserve:el('preserved').value,ratio:el('trialRatio').valueAsNumber,shift:el('trialShift').valueAsNumber}):
   restyle(h,{theme:(h.c.theme+1)%lib.themes.length});
  const after=generate(lib,options);
  const lines=[];
  if(!shape){
   const diff=styleDiff(h,after);
   if(!diff.ok)throw Error('Изменилось задание · '+diff.deviations[0].path);
   lines.push('Проверено проёмов '+diff.summary.checked.openings+' · геометрия, роли, стекло и задание сохранены. Ручные цвета сброшены.');
  }
  for(const [house,name] of [[h,'Исходный'],[after,'Копия']]){
   const w=house.walls[i],v=w.openings[j],d=house.metrics.details[i].items[j];
   const box=document.createElement('div'),image=document.createElement('img');
   image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(wallImage(house,w));
   image.style.width='100%';image.alt=name;
   box.append(name+' · '+lib.themes[house.metrics.finishes.palette.selected].name,image);
   el('trialPair').append(box);
   lines.push(name+' · проём '+(v.width*(v.t-v.b)).toFixed(4)+' м² · стекло '+d.glass.toFixed(4)+' м²');
   for(const p of house.metrics.daylight?.points??[])lines.push(p.id+' · '+p.lux.toFixed(2)+' лк от неба');
  }
  trialCopy=after;
  el('trialStats').textContent=lines.join('\n');
  el('trialSave').disabled=el('trialSvg').disabled=false;
 }catch(e){el('trialStats').textContent=e.message}
}
el('trialTheme').onclick=()=>compareTrial(false);
el('trialShape').onclick=()=>compareTrial(true);
el('trialBox').onchange=()=>resetTrial();
el('trialSave').onclick=()=>download(JSON.stringify(trialCopy.c,null,2),'trial.json','application/json');
el('trialSvg').onclick=()=>download(sheet(trialCopy),'trial.svg','image/svg+xml');
el('trialDemo').onclick=()=>{el('trialBox').open=true;el('lightExample').click()};
const showEditor21=editor21({update,generate,lib,resetExample:c=>{roleRestore=undefined;update(c)}});
const studio=lib.houses?studio25():null;
if(studio)studio.start();else openExample();
function joinText(report){
 const lines=['Зелёный · проход в общей стене. Охра · другой проём.', 'Проходы от пола · ширина от '+report.minWidth+' м, высота от '+report.minHeight+' м'];
 for(const floor of report.floors){
  for(const join of floor.joins){
   if(!join.present)continue;
   const name='Этаж '+floor.floor+' · стена '+(join.wall+1);
   if(!join.known){lines.push(name+' · нет плана');continue}
   lines.push(name+' · проходов '+join.count+' · '+join.totalWidth.toFixed(2)+' м');
   if(join.blank)lines.push('Глухой стык');
   if(join.highThresholds.length)lines.push('С порогом · '+join.highThresholds.length);
   if(join.lowOpenings.length)lines.push('Низких · '+join.lowOpenings.length);
   if(join.narrow.length)lines.push('Узких · '+join.narrow.length);
  }
 }
 lines.push('Веранды между корпусами · '+report.external.count);
 return lines.join('\n');
}

function clearOptions(){
 el('shortCards').replaceChildren();
 el('shortLog').textContent=el('choiceStatus').textContent='';
}
for(const id of ['glassGoal','glassBand','distinct','varyProfile','adaptArea'])el(id).oninput=clearOptions;
el('pickLayouts').onclick=()=>{
 clearOptions();
 if(!current)return;
 const c=current.c,goal=el('glassGoal'),glass=goal.value===''&&!goal.validity.badInput?null:goal.valueAsNumber/100;
 try{
  const {pool,selected}=shortlist(lib,c,generate,{glass,tolerance:el('glassBand').valueAsNumber/100,
   adaptArea:el('adaptArea').checked,minDifference:el('distinct').valueAsNumber/100,varyProfile:el('varyProfile').checked});
  const pct=v=>(100*v).toFixed(1)+'%';
  const label=p=>lib.profiles[p.profile].name+' · '+p.seed+(p.glass===undefined?'':' · '+pct(p.glass));
  el('choiceStatus').textContent='Попыток '+pool.length+' · прошли '+pool.filter(p=>!p.rejection).length+' · показано '+selected.length+
   (selected.length?' · Вход и тыл. Выберите вариант для просмотра всех стен и 3D.':' · В этом переборе решений нет.');
  el('shortLog').textContent=pool.map(p=>label(p)+(p.target===null?'':' · цель проёмов '+pct(p.target))+' · '+(p.rejection??p.reason??('№ '+p.rank))).join('\n');
  for(const p of selected){
   const input={...c,seed:p.seed,profile:p.profile,target:p.target},h=generate(lib,input),card=document.createElement('div');
   const title=document.createElement('strong');
   title.textContent=p.rank+'. '+label(p);
   card.append(title);
   const rear=h.walls.filter(w=>!w.block&&w.index!==0).sort((a,b)=>b.start[1]+b.end[1]-a.start[1]-a.end[1])[0];
   for(const w of [h.walls[0],rear]){
    const img=document.createElement('img');
    img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(wallImage(h,w));
    img.style.cssText='display:block;width:100%;height:130px';img.alt='Стена '+(w.index+1);
    card.append(img);
   }
   const note=document.createElement('p'),apply=document.createElement('button');
   note.textContent='Окон '+p.count+' · '+(p.rank===1?(glass===null?'первый допустимый':'ближе всего к цели'):'минимум с предыдущими ≈ '+pct(p.distance));
   apply.textContent='Открыть вариант '+p.rank;
   apply.onclick=()=>update(input);
   card.append(note,apply);
   el('shortCards').append(card);
  }
 }catch(e){clearOptions();el('choiceStatus').textContent=e.message}
};
