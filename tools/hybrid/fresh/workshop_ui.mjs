import {edit,scope} from './workshop.mjs';
import {geometry,palettes,sides} from './drawing.mjs';
import {diagram,elevation,sheet} from './paper.mjs';
import {capture,fetchPlan,realize,restore} from './workshop_file.mjs';
import {traceStorageName,prepare,decode,encode} from './trace.mjs';
import {mount} from './workshop_scene.mjs';
const $=id=>document.getElementById(id);
const mm=v=>Math.round(v*1000);
const projects=await (await fetch('workshop/projects.json')).json();
const records=new Map();
let trace;
const profile={wide:'ставни',flat:'наличники',bare:'без отделки'};
const why={roof:'не хватает высоты',floor:'нижний край пересекает пол',neighbor:'тесно между окнами',door:'мешает дверь',corner:'близко к углу',step:'пролёт меньше половины шага',width:'не хватает ширины'};
const tones={chalk:'Мел и хвоя',ochre:'Охра и терракота',pine:'Шалфей и медь'};
const title=id=>sides[id[0]]+' · '+id[1]+' этаж · окно '+id.split('.')[1];
const current=()=>windows.find(w=>w.id===selected);
const fresh=()=>({changes:[],profile:'wide',palette:'chalk'});
let input,record,state,model,view,scene,windows,selected,pose='3d',ticket=0;
function error(message=''){
 $('error').textContent=message;
 $('error').hidden=!message;
}
function save(name,data,type){
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob([data],{type}));link.download=name;
 link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000);
}
function options(){
 const mode=$('mode').value;
 return {mode,rule:$('rule').value,step:mode==='given'?3:+$('step').value,width:mode==='given'?1.2:+$('width').value};
}
function sync(){
 const {key,options}=input.source;
 $('project').value=key;
 $('mode').disabled=key==='trace';
 for(const [id,value] of Object.entries(options))$(id).value=value;
 $('density').hidden=options.mode!=='blind';
}
function recordKey(data){
 const {key,options}=data.source;
 return JSON.stringify([key,data.source.hash,options.mode,options.rule,options.step,options.width]);
}
function checkControls(opt){
 for(const [id,value] of Object.entries(opt)){
  if(![...$(id).options].some(o=>o.value===String(value)))throw Error('Неизвестный параметр');
 }
 if(opt.mode==='given'&&(opt.step!==3||opt.width!==1.2))throw Error('Неверные параметры');
}
function register(data){
 trace=data.trace;
 projects.trace=data.info;
 if(![...$('project').options].some(o=>o.value==='trace'))
  $('project').add(new Option(data.info.title,'trace'));
}
async function resolveInput(file){
 if(file?.version===2)return decode(file);
 const opt=file?file.options:options();
 const key=file?file.key:$('project').value;
 if(!file&&key==='trace')return prepare(trace,{...opt,mode:'given',step:3,width:1.2});
 if(key==='trace')throw Error('Для обмера нужен проект с исходными точками');
 return fetchPlan(projects,key,opt);
}
async function load(file=null){
 const id=++ticket;
 document.body.classList.add('pending');
 document.querySelectorAll('header button').forEach(b=>b.disabled=true);
 error();
 try{
  const data=await resolveInput(file);
  const opt=data.source.options;
  if(id!==ticket)return;
  const memo=recordKey(data);
  const loaded=data.record??(file?restore(data.source,data.rows,file):(records.get(memo)||fresh()));
  const before=realize(data.rows,opt,loaded);
  geometry(before,(data.info??projects[data.source.key]).hip);
  if(file)checkControls(opt);
  if(data.trace)register(data);
  input=data;record=loaded;records.set(memo,record);
  sync();selected=null;$('level').value=0;
  refresh(true);scene?.aim();show(scene?'3d':'all');
 }catch(e){
  if(id!==ticket)return;
  if(input)sync();error(e.message);
 }finally{
  if(id===ticket){
   document.body.classList.remove('pending');
   document.querySelectorAll('header button').forEach(b=>b.disabled=false);
  }
 }
}
function select(id){
 if(!windows.some(w=>w.id===id))return;
 selected=id;view.selected=id;
 $('window').value=id;
 $('scope').value='one';$('fit').checked=false;
 const w=current();
 $('low').value=mm(w.low);$('high').value=mm(w.high);
 $('measure').textContent=`Ширина ${mm(w.width)} мм · Верх до ${mm(w.limit)} мм`;
 $('level').value=Number(id[1])-1;
 const reason=w.why?' · '+why[w.why]:'';
 $('detail').textContent='У окна '+id+' — '+profile[w.trim]+reason+'.';
 preview();draw();
}
function request(){
 const value=key=>{
  const original=current()[key],shown=$(key).valueAsNumber;
  // Если поле не изменяли, не подменять дробный допуск округлением до миллиметра.
  return mm(original)===shown?original:shown/1000;
 };
 const low=value('low'),high=value('high');
 return {id:selected,scope:$('scope').value,low,high,fit:$('fit').checked};
}
function preview(){
 const box=$('preview'),button=$('apply');
 button.disabled=true;box.classList.remove('warn');
 try{
  const req=request(),ids=scope(state,req);
  const result=edit(state,req);
  const count=result.adjusted.filter(id=>ids.includes(id)).length;
  if(result.refused.length){
   const first=result.refused[0];
   box.textContent=`Правка отклонена. Для ${first.id} верх до ${mm(first.limit)} мм. Конфликтов — ${result.refused.length}.`;
   box.classList.add('warn');return;
  }
  if(record.changes.length>=500)throw Error('Достигнут предел 500 правок');
  const diff=result.replaced.length-state.replaced.length;
  const trim=diff?' Замены отделки '+(diff>0?'+':'')+diff+'.':'';
  const fit=count?` С коррекцией — ${count}.`:'';
  box.textContent=result.changed.length?`Изменится окон — ${result.changed.length} из ${ids.length}.${fit}${trim}`:'У выбранных окон уже такие отметки.';
  button.disabled=!result.changed.length;
 }catch(e){box.textContent=e.message;box.classList.add('warn')}
}
function report(){
 const blind=view.mode==='blind';
 const area=windows.reduce((n,w)=>n+w.width*(w.high-w.low),0);
 const findings=[
  [windows.length,blind?'Предложено окон':'Окон по плану'],
  [area.toFixed(1).replace('.',',')+' м²','Площадь проёмов окон'],
  [state.adjusted.length,'Привязано по высоте'],[state.replaced.length,'Замен отделки'],
  [blind?state.skips.length:record.changes.length,blind?'Пропущено окон или пролётов':'Применено правок']
 ];
 $('stats').innerHTML=findings.map(([v,k])=>`<div><b>${v}</b>${k}</div>`).join('');
 const rows=[];
 for(const w of windows){
  const button=`<button class="link" data-window="${w.id}">${w.id}</button>`;
  if(w.adjusted)rows.push(`${button} · Привязка — ${mm(w.low)}–${mm(w.high)} мм`);
  if(w.why){
   const flat=w.flatWhy?' · наличники — '+why[w.flatWhy]:'';
   rows.push(`${button} · ${profile[record.profile]} → ${profile[w.trim]}, ${why[w.why]}${flat}`);
  }
 }
 for(const s of state.skips){
  const spot='offset' in s?`окно на оси ${mm(s.offset)}`:`пролёт ${mm(s.lo)}–${mm(s.hi)}`;
  rows.push(`${sides[s.side]}, ${s.level+1} этаж · ${spot} мм — ${why[s.reason]}`);
 }
 $('issues').innerHTML=rows.map(s=>`<p>${s}</p>`).join('');
 $('explain').textContent=rows.length?`Посмотреть причины и места изменений (${rows.length})`:'Конфликтов и замен нет';
 $('more').open=rows.length>0&&$('more').open;
}
function refresh(newPlan=false){
 const {key,options}=input.source,project=projects[key];
 state=realize(input.rows,options,record);
 model=geometry(state,project.hip);
 windows=state.rows.flatMap(r=>r.windows);
 view={selected,palette:record.palette,mode:options.mode,author:project.author,name:project.title};
 $('trim').value=record.profile;
 $('undo').disabled=$('reset').disabled=!record.changes.length;
 $('window').replaceChildren(...windows.map(w=>new Option(title(w.id),w.id)));
 if(newPlan){
  $('level').replaceChildren(...Array.from({length:state.rows.length/4},(_,i)=>new Option('Этаж '+(i+1),i)));
  $('source').textContent='По плану '+project.title+' · '+project.author+' ↗';$('source').href=project.url;
  $('original').hidden=key==='trace';
  $('original').href='./?house='+({skr:'vitsippan',kit:'KIT-FZK'}[key]||key);
  $('limitations').textContent='Исследовательский эскиз. Известен силуэт дома. Окна прямоугольные, двери условно 2,10 м. Показаны наружные стены без внутренних помещений, свесов и балконов. Отметки от пола этажа. Правки хранятся до перезагрузки страницы отдельно для каждого сочетания входов.';
  if(key==='trace')$('limitations').textContent='Разрывы по вашему обмеру. Исходные точки сохраняются в JSON. Высоты окон и дверей условны. '+$('limitations').textContent;
  $('planSize').textContent=`${model.width} × ${model.depth} м`.replaceAll('.',',');
 }
 for(const b of $('tones').children)b.setAttribute('aria-pressed',String(b.value===record.palette));
 select(selected||windows[0].id);report();
}
function show(next){
 pose=next;
 $('model').hidden=pose!=='3d';$('paper').hidden=pose==='3d';
 $('home').hidden=pose!=='3d';$('level').hidden=pose!=='plan'||state.rows.length===4;
 for(const b of $('pose').children)b.setAttribute('aria-pressed',String(b.dataset.pose===pose));
 $('guide').textContent=pose==='3d'?'Тяните для поворота · Выберите окно':pose==='plan'?'Проекция всех проёмов этажа, включая верхние':'Выберите окно на любом фасаде';
 draw();
}
function draw(){
 const focus=selected[0];
 $('paper').classList.toggle('divided',pose==='all');
 $('strip').innerHTML=Object.entries(sides).map(([k,name])=>
  `<button data-side="${k}" class="${focus===k?'focus':''}"><span>${name}</span>${elevation(model,k,view)}</button>`).join('');
 if(pose==='3d')scene?.show(model,view);
 else if(pose==='plan')$('paper').innerHTML=diagram(model,view,+$('level').value);
 else $('paper').innerHTML=[...'SENW'].map(k=>elevation(model,k,view)).join('');
}
function focusSide(event){
 const w=event.target.closest('[data-window]');
 if(w){
  select(w.dataset.window);
  if(pose==='3d')scene.aim(selected[0]);
  return;
 }
 const side=event.target.closest('[data-side]')?.dataset.side;
 if(!side)return;
 const window=windows.find(w=>w.id[0]===side);
 if(window)select(window.id);
 if(scene){show('3d');scene.aim(side)}
}
function actions(){
 $('inputs').onchange=()=>load();
 $('window').onchange=e=>{
  select(e.target.value);
  if(pose==='3d')scene.aim(selected[0]);
 };
 for(const id of ['low','high','fit','scope'])$(id).oninput=preview;
 for(const b of document.querySelectorAll('[data-low]'))b.onclick=()=>{
  $('low').value=b.dataset.low;$('high').value=b.dataset.high;preview();
 };
 $('apply').onclick=()=>{
  const cmd=request(),result=edit(state,cmd);
  if(result.refused.length||!result.changed.length)return;
  record.changes.push(cmd);refresh();
  const fitted=result.adjusted.filter(id=>scope(state,cmd).includes(id)).length;
  $('preview').textContent='Изменено окон — '+result.changed.length+'. С коррекцией — '+fitted+'.';
 };
 $('undo').onclick=()=>{record.changes.pop();refresh()};
 $('reset').onclick=()=>{record.changes=[];refresh()};
 $('trim').onchange=e=>{record.profile=e.target.value;refresh()};
 $('glb').onclick=async()=>{
  const shell=model,meta=input.source,style={...view};
  try{
   $('glb').disabled=true;
   const {glb}=await import('./glb.mjs');
   const bytes=await glb(shell,style,meta);
   save(meta.key+'-facades.glb',bytes,'model/gltf-binary');
  }catch(e){error('Выгрузка GLB прервана. '+e.message)}
  finally{$('glb').disabled=document.body.classList.contains('pending')}
 };
 $('svg').onclick=()=>save(input.source.key+'-facades.svg',sheet(model,view),'image/svg+xml');
 $('save').onclick=()=>{
  const {source,rows,trace}=input;
  const file=trace?encode(input,record):capture(source,rows,record);
  save(source.key+'-plan.json',JSON.stringify(file,null,2),'application/json');
 };
 $('open').onclick=()=>$('upload').click();
 const upload=$('upload');
 upload.onchange=async()=>{
  const [file]=upload.files;
  upload.value='';
  if(!file)return;
  try{
   if(file.size>300000)throw Error('Слишком большой файл');
   await load(JSON.parse(await file.text()));
  }catch{error('Некорректный файл проекта')}
 };
 for(const b of $('pose').children)b.onclick=()=>show(b.dataset.pose);
 $('home').onclick=()=>scene?.aim();
 $('level').onchange=()=>{
  const next=windows.find(w=>w.id[1]===(+$('level').value+1).toString());
  if(next)select(next.id);else draw();
 };
 for(const block of ['issues','strip','paper'])$(block).onclick=focusSide;
}
for(const [key,p] of Object.entries(projects))$('project').add(new Option(p.title,key));
for(const [key,t] of Object.entries(palettes)){
 const b=document.createElement('button');b.value=key;
 b.setAttribute('aria-label',tones[key]);b.title=tones[key];
 b.style.background=`linear-gradient(120deg,${t.wall} 52%,${t.shutter} 52%)`;
 b.onclick=()=>{record.palette=key;refresh()};$('tones').append(b);
}
const params=new URLSearchParams(location.search);
if(Object.hasOwn(projects,params.get('house')))$('project').value=params.get('house');
if(params.get('mode')==='blind')$('mode').value='blind';
try{scene=mount($('model'),select)}catch{$('pose').firstElementChild.disabled=true}
actions();
if(params.get('house')==='trace'){
 try{
  const draft=JSON.parse(sessionStorage.getItem(traceStorageName));
  if(!draft)throw Error('Нет обмера в этой вкладке. Откройте сохранённый JSON или начните новый обмер.');
  register(await prepare(draft,{...options(),mode:'given',step:3,width:1.2}));
  $('project').value='trace';
  await load();
 }catch(e){await load();error(e.message)}
}else await load();
