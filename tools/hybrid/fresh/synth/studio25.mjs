import {inspect27} from './study27.mjs';
import {samples30} from './samples30.mjs';
import {controls30} from './controls30.mjs';
import {plots,styles,houseInput} from './yard.mjs';
import {project24} from './project24.mjs';
import {snapshot25,restore25,link25,garden25,peers25} from './project25.mjs';

function studio25(){
 const cards=lib.houses,cardOf=y=>cards.find(c=>c.id===y.house);
 let readToken=0;
 let yard=project24(cards,new URLSearchParams(location.search)),bounds,buildingBounds,focus=false;
 const message=text=>el('message25').textContent=text;
 const snapshot=()=>snapshot25(current.c,yard,[angle,lift,zoom],focus);
 const fields=['garden','plot','grade','priority','front','day','row'];
 const buttons=['save25','link25'];
 function busy(value){
  ++readToken;
  for(const id of buttons)el(id).disabled=value;
  el('site25').inert=value&&!!current;
  if(!value)el('next').disabled=false;
 }
 function contacts(h){
  const {joints,supports}=inspect27(h);
  const lines=joints.map(j=>{
   const fit=j.matches&&j.clear?'примыкание совпало, проёмы свободны':'проверьте примыкание и проёмы';
   const water=j.drop===undefined?'':', перепад '+Number(j.drop.toFixed(2))+' м, сток до выпуска '+
    (j.drained?'подтверждён':'не подтверждён');
   return 'Стена '+(j.wall+1)+' · '+fit+water+'.';
  });
  for(const [i,s] of supports.entries()){
   const where='Площадка '+(i+1)+', стена '+(h.decks[s.deck].wall+1)+' · ';
   lines.push(where+(s.status==='posts'?'контакты стоек с плитой и землёй · 4 из 4.':
    'опирание не подтверждено. Контактов стоек · '+s.contacts+'.'));
  }
  if(lines.length)lines.push('Проверена только геометрия дома, без расчёта прочности и гидравлики.');
  return lines.join(' ');
 }
 function prepare(h,p){
  const report=contacts(h);
  const state=p?.yard??yard;
  try{
   const garden=garden25(h,state,cardOf(state));
   const plan=garden.rows[garden.index].plan;
   return {state,report,garden,land:yardScene(h,plan,garden.style)};
  }catch(e){
   return {state,report,error:e.message};
  }
 }
 function commit(next,scene25,p){
  const {land,state,garden,error}=scene25;
  buildingBounds=new T.Box3().setFromObject(next);
  if(land){land.name='garden25';next.add(land)}
  bounds=land?new T.Box3().setFromObject(next):null;
  yard=state;
  if(p){
   focus=p.focus;
   [angle,lift,zoom]=p.camera;
   roleRestore=undefined;
  }
  clear30(yard.house);
  message('');
  showSource(cardOf(state));
  el('check27').textContent=scene25.report;
  el('check27').hidden=!scene25.report;
  showSite25(state,garden,error);
  el('glb').textContent=land?'↓ GLB с участком':'↓ GLB дома';
 }
 function frame(ratio){
  if(!bounds)return false;
  const box=focus?buildingBounds:bounds;
  const target=box.getCenter(new T.Vector3()),extent=box.getSize(new T.Vector3());
  camera.position.set(Math.sin(angle)*Math.cos(lift),Math.sin(lift),Math.cos(angle)*Math.cos(lift))
   .multiplyScalar(95).add(target);
  camera.lookAt(target);
  const x=Math.abs(Math.cos(angle)),z=Math.abs(Math.sin(angle));
  const wide=x*extent.x+z*extent.z;
  const high=Math.sin(lift)*(z*extent.x+x*extent.z)+Math.cos(lift)*extent.y;
  const size=Math.max(wide/ratio,high)*.53/zoom;
  Object.assign(camera,{left:-size*ratio,right:size*ratio,top:size,bottom:-size});
  return true;
 }
 function showSource(card){
  el('style25').value=card.style;
  el('shape25').value=card.input.plan;
  el('floors25').value=card.input.floors;
  el('fixed25').value=Number(card.locked);
  el('source25').textContent=card.id+' · Открытие заменит правки дома. '+(card.reason??'');
 }
 function showSite25(state,garden,error){
  const row=el('row25'),list=el('rows25'),result=el('result25');
  row.replaceChildren(new Option('По приоритету',''));
  list.replaceChildren();
  garden?.rows.forEach((r,i)=>{
   row.add(new Option('№ '+(i+1),i));
   const line=document.createElement('p');
   line.textContent=summary25(r,i);
   if(i===garden.index)line.style.fontWeight='bold';
   list.append(line);
  });
  for(const k of fields)el(k+'25').value=state[k]??'';
  result.classList.toggle('warning',!!error);
  el('section').innerHTML='';
  if(error){result.textContent='Без сада · '+error;return}
  const {rows,index,style,reason}=garden,r=rows[index],t=r.plan.terrain;
  if(t)el('section').innerHTML=gradeSection(r.plan,plots[state.plot].name).html;
  const grade=t?' Выемка '+t.cut.toFixed(1)+' м³, насыпь '+t.fill.toFixed(1)+' м³.':'';
  result.textContent=style.name+' · '+Math.round(r.plan.area)+' м². '+reason+' '+summary25(r,index)+grade;
 }
 function summary25(r,i){
  const pct=n=>n.toFixed(1)+'%';
  return '№ '+(i+1)+' · '+r.path.toFixed(1)+' м · '+r.steps+' ступ. · улица '+pct(r.street)+
   ' · солнце '+pct(r.sun)+(r.sunWithoutNeighbours!==r.sun?' (без соседей '+pct(r.sunWithoutNeighbours)+')':'')+
   ' · окна '+pct(r.view);
 }
 function changeYard(k){
  if(!current)return;
  const value=el(k+'25').value;
  const parsed=value===''?undefined:typeof yard[k]==='string'?value:Number(value);
  const state={...yard,row:undefined,[k]:parsed};
  if(k==='front'&&current.c.plot){
   const input={...current.c,plot:{...current.c.plot,front:parsed}};
   return update(input,undefined,snapshot25(input,state,[angle,lift,zoom],focus));
  }
  const p=snapshot25(current.c,state,[angle,lift,zoom],focus);
  const next=prepare(current,p),old=group.getObjectByName('garden25');
  if(!old||!next.land){update(current.c,undefined,p);return}
  group.remove(old);release(old);
  commit(group,next);busy(false);
  paint();
 }
 function openCard(card,state=yard){
  if(!card)return;
  const camera25={front:[.52,.8,1],back:[3.58,.86,1],top:[0,Math.PI/2,1]};
  const p=snapshot25(card.input,{...state,house:card.id},camera25[state.view]);
  return update(p.input,undefined,p);
 }
 function load(text){
  try{
   const p=restore25(cards,text);
   return update(p.input,undefined,p);
  }catch(e){message('Проект не загружен · '+e.message)}
 }
 const examples=new Map(samples30.map(([name,input],i)=>[String(i),{name,input}]));
 examples.set('support',{name:'Крыло, сток и опоры площадки'});
 const names28={
  secondLight:'Второй свет',garage:'Гараж и подъезд',veranda:'Веранда',loggia:'Лоджия',
  terrace:'Терраса',balcony:'Балкон',porch:'Крыльцо',seams:'Швы облицовки',
  narrow:'Узкий модуль',wide:'Широкий модуль',scaleSmall:'Мелкие детали',scaleLarge:'Крупные детали',
  equipment:'Инженерное оборудование',day:'Дневной свет',night:'Ночной свет',lighting:'Подсветка'
 };
 for(const [key,input] of Object.entries(lib.functional28))examples.set(key,{name:names28[key],input});
 function openDemo(key){
  if(key==='neighbour')return load(JSON.stringify(lib.context29['8-4']));
  const id=key==='shift'?'0':key==='compound'?'4':key;
  const sample=examples.get(id);
  if(!sample){message('Неизвестный пример. Выберите решение из списка.');return}
  el('sample30').value=id;
  if(id==='support')return load(JSON.stringify(lib.support27));
  const input={grade:0,...structuredClone(sample.input)};
  const card=cards.find(c=>c.input.plan===input.plan&&c.input.floors===(input.floors??lib.defaults.floors)&&!c.locked);
  if(!card){message('Нет исходного дома для примера');return}
  const state=project24(cards,new URLSearchParams({house:card.id,garden:'0'}));
  const camera=['secondLight','loggia','veranda'].includes(id)?[3.43,.34,1]:[.55,.47,1];
  return update(input,undefined,snapshot25(input,state,camera,true));
 }
 async function start(){
  const host=window.frameElement;
  if(host&&new URLSearchParams(location.search).has('orbit')){
   syncProjectAddress=undefined;
   document.body.classList.add('orbit30');
   sun.shadow.mapSize.set(1024,1024);
   await load(location.hash);
   if(!current||!bounds){
    host.dispatchEvent(new Event('orbiterror'));
    return;
   }
   const initial=[angle,lift];
   const draw=(dx,dy)=>{
    angle=initial[0]-dx;
    lift=Math.max(.07,Math.min(1.48,initial[1]+dy));
    paint();
   };
   renderer.domElement.addEventListener('webglcontextlost',()=>host.dispatchEvent(new Event('orbiterror')));
   host.dispatchEvent(new CustomEvent('orbitready',{detail:draw}));
   return;
  }
  if(location.hash.startsWith('#gf25='))await load(location.hash);
  else if(new URLSearchParams(location.search).has('demo'))await openDemo(new URLSearchParams(location.search).get('demo'));
  if(!current){
   const query=new URLSearchParams(location.search);
   const replaced=Object.keys(yard).filter(k=>query.has(k)&&
    (yard[k]===undefined||query.get(k)!==String(yard[k])));
   const warning=el('message25').textContent||(replaced.length?
    'Ссылка 2.4 содержит неверные параметры. Использованы значения по умолчанию для '+replaced.join(', ')+'.':'');
   await openCard(cardOf(yard));
   if(warning)message(warning);
  }
 }
 function files(){
  syncProjectAddress=projectAddress25(snapshot,link25,message);
  el('save25').onclick=()=>download(JSON.stringify(snapshot(),null,2),'project.json','application/json');
  el('load25').onclick=()=>el('file25').click();
  el('file25').onchange=async e=>{
   const file=e.target.files[0];
   if(!file)return;
   e.target.value='';
   const token=++readToken;
   try{
    const text=await file.text();
    if(token===readToken)await load(text);
   }catch(err){
    if(token===readToken)message('Ошибка чтения · '+err.message);
   }
  };
  el('link25').onclick=async()=>{
   const url=syncProjectAddress(true);
   if(!url)return;
   try{await navigator.clipboard.writeText(url);message('Ссылка скопирована')}
   catch{message('Ссылка на проект в адресной строке')}
  };
  window.addEventListener('hashchange',()=>{
   if(location.hash.startsWith('#gf25='))load(location.hash);
  });
 }
 function compare25(){
  const cardToCompare=chosenCard();
  if(!cardToCompare)return;
  const grid=el('grid25'),dialog=el('peers25');
  grid.replaceChildren();
  for(const card of peers25(cards,cardToCompare)){
   const h=generate(lib,card.input);
   const item=document.createElement('button'),image=new Image();
   image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(elevation21(h,h.walls[0]));
   image.alt=card.id;
   item.append(image,card.label);
   item.onclick=()=>{
    dialog.close();
    openCard(card,{...yard,row:undefined});
    stage.scrollIntoView();
   };
   grid.append(item);
  }
  dialog.showModal();
 }
 function chosenCard(){
  const card=cards.find(c=>c.style===+el('style25').value&&c.input.plan===el('shape25').value&&
   c.input.floors===+el('floors25').value&&Number(c.locked)===+el('fixed25').value);
  if(!card)message('Нет карточки для выбранного сочетания. Измените параметры исходного дома.');
  return card;
 }
 function context29(){
  const profile=el('profile29'),density=el('density29');
  for(const [id,label] of new Map(cards.map(c=>[c.style,c.label])))profile.add(new Option(label,id));
  profile.add(new Option('Сдвиг второго этажа','upper'));
  profile.value='8';
  for(let n=0;n<=4;n++)density.add(new Option(n,n));
  density.value='4';
  profile.onchange=()=>density.disabled=profile.value==='upper';
  el('context29').onclick=()=>{
   const key=density.disabled?'upper':profile.value+'-'+density.value;
   load(JSON.stringify(lib.context29[key]));
  };
 }
 function setup25(){
  context29();
  el('nav30').hidden=location.protocol==='file:';
  for(const a of document.querySelectorAll('#tools25 a[href^="#"]'))a.onclick=e=>{
   e.preventDefault();el(a.hash.slice(1)).scrollIntoView();
  };
  el('links21').hidden=true;
  const samples=el('sample30');
  for(const [id,{name}] of examples)samples.add(new Option(name,id));
  el('open30').onclick=()=>openDemo(samples.value);
  document.title='GenFacade 3.1 · Подбор домов';
  el('offline').download='GenFacade31.html';
  stage.append(el('view25'));
  form.before(el('side25'));el('side25').append(form);
  for(const [id,title] of new Map(cards.map(c=>[c.style,c.label])))el('style25').add(new Option(title,id));
  for(const id of new Set(cards.map(c=>c.input.plan)))el('shape25').add(new Option(lib.plans[id].name,id));
  plots.forEach((p,i)=>el('plot25').add(new Option(p.name,i)));
  styles.forEach((s,i)=>el('garden25').add(new Option(s.name,i)));
  for(const k of fields)el(k+'25').onchange=()=>changeYard(k);
  el('start25').onclick=()=>openCard(chosenCard(),{...yard,row:undefined});
  el('compare25').onclick=compare25;
 }
 function controls25(){
  el('next').onclick=()=>openCard(cards[Math.floor(Math.random()*cards.length)],{...yard,row:undefined});
  el('reset').onclick=()=>openCard(cardOf(yard),{...yard,row:undefined});
  el('reset').textContent='К исходному дому';
  el('walls25').onclick=()=>el('toSheet21').click();
  el('basis25').onclick=()=>el('evidence').showModal();
  el('whole25').onclick=()=>{focus=false;angle=.52;lift=.8;zoom=1;paint()};
  el('near25').onclick=()=>{focus=true;angle=.48;lift=.38;zoom=1;paint()};
  el('top25').onclick=()=>{focus=false;angle=0;lift=Math.PI/2;zoom=1;paint()};
  stage.onwheel=e=>{
   e.preventDefault();zoom=Math.min(8,Math.max(.25,zoom*Math.exp(-e.deltaY*.001)));paint();
  };
  files();
 }
 const clear30=controls30(lib,snapshot,p=>update(p.input,undefined,p));
 setup25();controls25();
 return {start,busy,prepare,commit,frame,message};
}
