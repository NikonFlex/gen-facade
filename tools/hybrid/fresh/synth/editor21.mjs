import {profiles21,variants21} from './styles21.mjs';
import {example21} from './examples21.mjs';
import {effects21,lamps21,patterns21} from './appearance21.mjs';
import {catalog21} from './registry21.mjs';
import {available21,pin21} from './decor21.mjs';
const names={wall:'Стены',shape:'Форма окон',trim:'Оконная отделка',door:'Вход',porch:'Крыльцо',
 deck:'Террасы',roof:'Крыша',light:'Свет',garden:'Участок',equipment:'Оборудование'};
const byId=id=>document.getElementById(id);
const labels=new Map(catalog21.map(([id,,,label])=>[id,label]));
const value=(id,v)=>{byId(id).value=v??''};
const unique=items=>[...new Set(items)];
const ids=d=>unique([...(d.required??[]),...(d.items??[]),...(d.forbid??[]),...(d.locks??[]).map(l=>l.id)]);
const selected=()=>Number(byId('part21').value);
const row=()=>catalog21.find(([id])=>id===selected());
function selectList(){
 const select=byId('part21');
 for(const [family,label] of Object.entries(names)){
  const group=document.createElement('optgroup');
  group.label=label;
  for(const [id,f,,title] of catalog21)if(f===family&&available21.includes(id)){
   group.append(new Option(id+' · '+title,id));
  }
  if(group.children.length)select.append(group);
 }
 value('part21',9);
}
function options(d,fill){
 const id=selected(),lock=d.locks?.find(l=>l.id===id);
 const o=lock?.opts??{...d,...d.overrides?.[id]};
 value('size21',o.scale??1);
 value('paint21',o.color??fill??'#70462f');
 byId('custom21').checked=!!o.color;
 value('mat21',o.material);
 value('wall21',o.wall===undefined?'':o.wall+1);
 value('floor21',o.floor);
 value('opening21',o.opening===undefined?'':o.opening+1);
 value('family21',d.families?.[row()[1]]);
 byId('lock21').textContent=lock?'Открепить':'Закрепить';
 for(const field of document.querySelectorAll('#options21 input,#options21 select,#items21,#required21,#forbid21,#remove21')){
  field.disabled=!!lock;
 }
 byId('selection21').textContent=lock?'Группа '+id+' закреплена. Открепите для правки.':fill?'Группа '+id+' · все стены с этой деталью':'';
}
function readOptions(){
 const o={scale:byId('size21').valueAsNumber};
 if(byId('custom21').checked)o.color=byId('paint21').value;
 if(byId('mat21').value)o.material=byId('mat21').value;
 for(const k of ['wall','floor','opening']){
  const input=byId(k+'21');
  if(input.value!=='')o[k]=input.valueAsNumber-(k==='floor'?0:1);
 }
 return o;
}
export function change21(d,action,id,opts){
 const o=structuredClone(d);
 for(const key of ['items','required','forbid']){
  if(key===action){
   o[key]??=[];
   if(!o[key].includes(id))o[key].push(id);
  }else if(o[key])o[key]=o[key].filter(i=>i!==id);
 }
 o.overrides??={};
 if(action==='remove'){
  delete o.overrides[id];
  o.locks=o.locks?.filter(l=>l.id!==id)??[];
 }else o.overrides[id]=opts;
 return o;
}
function showChips(d,choose){
 const nav=byId('chips21');
 nav.replaceChildren();
 for(const id of ids(d)){
  const chip=document.createElement('button');
  chip.textContent=(d.forbid?.includes(id)?'× ':d.required?.includes(id)?'◆ ':'')+labels.get(id);
  chip.onclick=()=>choose(id);
  chip.setAttribute('aria-pressed',String(selected()===id));
  nav.append(chip);
 }
}
function explain(h){
 const log=h?.decor?.log??[],target=byId('reason21');
 target.replaceChildren();
 for(const r of log){
  const item=document.createElement('div');
  item.textContent=labels.get(r.id)+(r.wall===null?' · весь дом':' · стена '+(r.wall+1))+' · '+r.reason+(r.count?' ('+r.count+')':'');
  target.append(item);
 }
 byId('summary21').textContent='Размещено видов · '+new Set(log.filter(r=>r.status==='applied').map(p=>p.id)).size+
  '　/　Пропусков по стенам · '+log.filter(r=>r.status==='skip').length;
}
// Keep only accepted decor inputs. A different house starts a new history.
export function history21(history,action,current,decor){
 if(!history)return {past:[],future:[]};
 const {past,future}=history;
 if((action==='undo'&&!past.length)||(action==='redo'&&!future.length))return {past,future,decor:current};
 if(action==='undo')return {past:past.slice(0,-1),decor:past.at(-1),future:[...future,current]};
 if(action==='redo')return {past:[...past,current],decor:future.at(-1),future:future.slice(0,-1)};
 return {past:[...past.slice(-29),current],decor,future:[]};
}
function groupId(h,node){
 const key=node.dataset.gf21;
 return key?h.decor.parts.find(p=>p.key===key)?.id:h.decor.rooftop?.id;
}
function highlight(h,id,clicked){
 const keys=new Set(h?.decor?.parts.filter(p=>p.id===id).map(p=>p.key));
 let first;
 for(const node of byId('drawing').querySelectorAll('[data-gf21],[data-gf21-roof]')){
  const active=keys.has(node.dataset.gf21)||Number(node.dataset.gf21Roof)===id;
  node.classList.toggle('selected21',active);
  if(active)first??=node;
 }
 return (clicked??first)?.querySelector('polygon')?.getAttribute('fill');
}
export function editor21({update,generate,lib,resetExample}){
 let h,settings={},d={},history=history21(),active=false;
 const panel=byId('decor21');
 const apply=async(decor,action='edit')=>{
  if(!h||panel.inert)return;
  const next=history21(history,action,settings.decor,decor);
  const input={...settings,decor:next.decor};
  if(next.decor===undefined)delete input.decor;
  if(action==='edit'&&JSON.stringify(settings.decor)===JSON.stringify(decor)){explain(h);return}
  try{generate(lib,input)}
  catch(e){
   value('density21',d.density??4);
   value('family21',d.families?.[row()[1]]);
   byId('summary21').textContent=e.message;
   return;
  }
  panel.inert=true;
  try{await update(input,next)}finally{panel.inert=false}
 };
 const choose=(id,clicked)=>{
  active=true;
  value('part21',id);
  options(d,highlight(h,id,clicked));
  showChips(d,choose);
 };
 byId('drawing').onclick=e=>{
  const group=e.target.closest('[data-gf21],[data-gf21-roof]');
  if(!group||!h?.decor)return;
  const id=groupId(h,group);
  if(!available21.includes(id))return;
  choose(id,group);
  byId('options21').open=true;
  byId('part21').focus({preventScroll:true});
  byId('decor21').scrollIntoView({block:'start'});
 };
 byId('toSheet21').onclick=()=>{
  byId('walls').open=true;
  (byId('drawing').querySelector('.selected21')??byId('walls')).scrollIntoView({block:'center'});
 };
 byId('undo21').onclick=()=>apply(undefined,'undo');
 byId('redo21').onclick=()=>apply(undefined,'redo');
 selectList();
 setupRecipes({get:()=>d,apply,update:resetExample});
 const lights=setupLights(()=>d,apply);
 byId('part21').onchange=()=>choose(selected());
 byId('paint21').oninput=()=>{byId('custom21').checked=true};
 for(const a of ['items','required','forbid','remove'])byId(a+'21').onclick=()=>apply(change21(d,a,selected(),readOptions()));
 byId('density21').onchange=e=>apply({...d,density:Number(e.target.value)});
 byId('family21').onchange=e=>{
  const families={...d.families},f=row()[1];
  if(e.target.value==='')delete families[f];else families[f]=Number(e.target.value);
  apply({...d,families});
 };
 byId('clear21').onclick=()=>apply(undefined);
 byId('decorDemo').onclick=()=>{
  const base=generate(lib,{plan:'bar',width:12,depth:8,deck:'none',grade:0,composition:'balanced',floors:2,seed:23});
  resetExample({...base.c,roles:base.brief.roles,fixed:base.walls.map(w=>w.openings),
   decor:{items:[9,5,6,7,37,60,74,133].filter(id=>available21.includes(id)),density:4}});
 };
 setupLock(()=>({d,h}),apply);
 return (house,next)=>{
  h=house;
  history=next??history21();
  byId('undo21').disabled=!history.past.length;
  byId('redo21').disabled=!history.future.length;
  if(!next)active=false;
  settings=h?.c??{};d=settings.decor??{};
  value('density21',d.density??4);
  options(d,active?highlight(h,selected()):undefined);
  showChips(d,choose);explain(h);lights(h??{});
 };
}
function setupLock(state,apply){
 byId('lock21').onclick=()=>{
  const {d,h}=state(),id=selected();
  const locks=d.locks??[];
  if(locks.some(l=>l.id===id))apply({...d,locks:locks.filter(l=>l.id!==id)});
  else if(h?.decor?.rooftop?.id===id||h?.decor?.parts.some(p=>p.id===id))apply({...d,locks:pin21(h,id)});
  else byId('summary21').textContent='Сначала разместите выбранную деталь';
 };
}

function setupLights(get,apply){
 for(const k of Object.keys(lamps21))byId('kelvin21').add(new Option(k,k));
 for(const [k,v] of Object.entries(patterns21))byId('roofPattern21').add(new Option(v,k));
 byId('applyLight21').onclick=()=>{
  const d=structuredClone(get());
  const kelvin=Number(byId('kelvin21').value),intensity=byId('intensity21').valueAsNumber;
  const roofPattern=byId('roofPattern21').value,time=Number(byId('time21').value);
  const items=(d.items??[]).filter(i=>!effects21.includes(i)||[122,123].includes(i));
  if(time)items.push(time);
  if(byId('windowLight21').checked)items.push(144);
  if(roofPattern)items.push(120);
  if(time||intensity!==0)items.push(147,148);
  delete d.roofPattern;
  apply({...d,items,kelvin,intensity,...(roofPattern?{roofPattern}:{})});
 };
 return h=>{
  const e=h.decor?.effects??{};
  value('time21',e.time==='evening'?145:e.time==='night'?146:'');
  value('kelvin21',e.kelvin??3000);value('roofPattern21',e.roofPattern);
  value('intensity21',e.intensity??1);byId('windowLight21').checked=!!e.windows;
 };
}

export function recipe21(d,profile){
 return {...d,items:[...profile.items]};
}
function setupRecipes({get,apply,update}){
 const profiles=[...profiles21,...variants21];
 for(const [index,p] of profiles.entries()){
  const label=p.id+' · '+p.label+(p.items.length?'':' · нет оснований');
  const option=new Option(label,index);
  option.disabled=!p.items.length;
  byId('style21').add(option);
 }
 byId('recipe21').onclick=()=>apply(recipe21(get(),profiles[Number(byId('style21').value)]));
 byId('sample21').onclick=()=>update(example21(selected()));
}
