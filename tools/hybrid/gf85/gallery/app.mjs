import {createSyncCameraController} from './viewport.mjs';
import {buildPreviewProject,buildStudioHref} from './state.mjs';
import {applyPatch} from './patch.mjs';
import {selection,directions,families,methods,scales} from './state85.mjs';

const $=id=>document.getElementById(id);
const fmt=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:1});
const camera=createSyncCameraController();
const data=await fetch('data.json').then(r=>r.json());
const {houses,records,results}=data;
const labels={...methods,...scales};
const hints=[
 'Проверить расстояние между окнами и углами.',
 'Проверить ширину окон и оставшиеся простенки.',
 'Согласовать ширину и высоту проёмов.',
 'Проверить сток с нижних кромок.',
 'Вернуть исходное покрытие за пределами входа.',
 'Изменить оттенок вставки у двери.'
];
const el=(tag,text,cls='')=>{
 const n=document.createElement(tag);
 n.textContent=text;
 n.className=cls;
 return n;
};
let id,target,mode;
const jump=(h,t,m)=>{location.hash=[h,families[t],m].join('/')};
function tab(parent,text,active,callback) {
 const b=el('button',text,active?'active':'');
 b.onclick=callback;
 b.setAttribute('aria-pressed',String(active));
 $(parent).append(b);
 return b;
}
for(const key of Object.keys(houses))$('home').add(new Option('Дом '+key,key));
$('home').onchange=()=>jump($('home').value,target,mode);
$('example').onclick=()=>jump('h11',1,'twelve');
$('plot').onchange=()=>show(false);
for(const key of ['street','garden'])$(key).onclick=()=>side(key);
function side(key) {
 camera.setSide(key);
 for(const opt of ['street','garden'])$(opt).classList.toggle('active',key===opt);
}

function navigation() {
 $('home').value=id;
 for(const key of ['summary','scales','tasks']) $(key).replaceChildren();
 for(const [key,text] of Object.entries(methods)) {
  const x=results.methods[key];
  const b=tab('summary',text,key===mode,()=>jump(id,target,key));
  b.dataset.mode=key;
  b.append(el('strong','S '+fmt(x.s)+'　 A '+fmt(x.a)),el('small',x.full+' из 90 полностью'));
 }
 for(const [key,text] of Object.entries(scales)) {
  tab('scales',text,key===mode,()=>jump(id,target,key)).dataset.mode=key;
 }
 directions.forEach((text,i)=>tab('tasks',text,i===target,()=>jump(id,i,mode)));
}

function item(parent,title,status,note,cls) {
 const row=el('div','','row '+cls);
 const copy=el('span',title);
 if(note)copy.append(el('small',note));
 row.append(copy,el('b',status));
 $(parent).append(row);
}
function reportIssues(base,t,rows,rec,run) {
 $('diagnostics').replaceChildren();
 t.rules.forEach((r,i)=>{
  const prior=base.rules[i].pass;
  const state=r.pass===null?'Неприменимо':r.pass?prior===false?'Исправлено':'Выполнено':
    prior===false?'Было в исходнике':'Новое замечание';
  const repair=r.pass===false?(r.repair||hints[i]):'';
  const values=r.readings?.length?'Замер '+r.readings.map(x=>x.toFixed(3).replace('.',',')).join(' / '):'';
  const limits=Array.isArray(r.limit)?r.limit.join('…'):(i<8?'≤ ':'≥ ')+r.limit;
  const details=values?values+' · '+limits+(i===10?'°':i===7?' м':''):'';
  item('diagnostics',r.label,state,[repair,details].filter(Boolean).join(' '),
   r.pass===null?'na':r.pass?'ok':'fail');
 });
 $('trail').replaceChildren();
 $('historyTitle').textContent=run?'Пробовали по порядку':'Варианты в каталоге';
 $('vision').textContent='';
 if(run?.delta!=null) {
  const diff=run.steps.at(-1)!==rec.runs.team.steps.at(-1);
  $('vision').textContent='CLIP · изменение сходства по четырём фасадам '+run.delta.toFixed(4).replace('.',',')+
   '. '+(diff?'Последний инструмент изменился.':'Последний инструмент остался тем же.')+
   ' Сад и освещённость на изображениях не оцениваются.';
  if(run.third===0)$('vision').append(el('strong',' До совета сохранялся исходник. Обе серии изображений одинаковы.'));
  if(rec.views) {
   for(const [i,views] of rec.views.entries()) {
    $('vision').append(el('span',i?'Перед четвёртой пробой':'Исходные виды','group-name'));
    const strip=el('span','','strip');
    for(const v of views) {
     const a=el('a','');
     a.href='views/'+v.key+'.png';
     a.target='_blank';
     a.rel='noopener';
     const img=el('img','');
     img.src=a.href;
     img.alt='Стена '+(v.wall+1);
     a.append(img);
     strip.append(a);
    }
    $('vision').append(strip);
   }
  }
 }
 const steps=run?run.steps:rows.map((_,i)=>i).slice(1);
 steps.forEach((i,k)=>{
  const tr=rows[i];
  const ok=tr.ok;
  const detail=ok?'A '+fmt(tr.a)+' · по 6 правилам '+fmt(tr.a6):
    tr.issues.map(x=>x.label+'. '+x.why+' '+x.next).join(' ')+
    ((tr.reason.match(/(?:свет|лучи) комнаты [0-9-]+/g)||[]).map(x=>' · '+x).join(''));
  item('trail',(k+1)+'. '+tr.label,ok?'S '+fmt(tr.s):'Отказ',detail,ok?'ok':'fail');
 });
 const issue=rec.scales.changed?'При том же выполнении просьбы новая шкала меняет выбор. ':'На этом доме обе шкалы выбрали один проект. ';
 $('explain').textContent=issue+(rec.scales.after!==rec.protectedPick?
  'Без защиты исчезает пояс. Контраст с ним перестаёт учитываться.':'Приоритет сохранения пояса не меняет этот итог.');
}

function show(reset) {
 const [key,job,which]=location.hash.slice(1).split('/');
 const prev=id+'-'+target;
 id=Object.hasOwn(houses,key)?key:'h11';
 target=families.includes(job)?families.indexOf(job):1;
 mode=Object.hasOwn(labels,which)?which:'twelve';
 if(reset&&prev!==id+'-'+target) {
  $('plot').checked=target===2;
  side(target===2?'garden':'street');
 }
 navigation();
 const rec=records.find(r=>r.house===id&&r.target===target);
 const home=houses[id];
 const [g,index]=selection(rec,mode);
 const rows=home.groups[g],t=rows[index],base=rows[0],run=rec.runs[mode];
 $('request').textContent='«'+rec.text+'»';
 $('kicker').textContent=id.toUpperCase()+'　/　'+labels[mode].toUpperCase();
 const summary=run?(run.correct?'Задача определена верно. ':'Выбрана другая задача — '+directions[g].toLowerCase()+'. В истории S относится к этой задаче. '):'Сравнение полного меню. ';
 const extra=mode==='hybrid'?(rec.runs.team.g!==rec.runs.rules.g?'Словарь и команда разошлись. Применены правила. ':'Словарь подтвердил выбор команды. '):'';
 $('outcome').textContent=extra+summary+'Лучший доступный S в исходной задаче — '+fmt(rec.ceiling)+'.';
 $('outcome').className=run&&!run.correct?'bad':'';
 $('label').textContent=index?t.label:'Оставлен исходник';
 if(index&&g===0&&t.facts.roofChanged) {
  const shape={gable:'Двускатная',shed:'Односкатная',hip:'Вальмовая'}[t.facts.roof];
  $('label').textContent=shape+' · '+(t.patch.input.set.rise??home.project.input.rise)+' м'+(t.facts.wood?' · дерево у входа':'');
 }
 const before=home.project,after=applyPatch(before,t.patch);
 const framing=$('plot').checked?'plot':'house';
 for(const [slot,p] of [['before',before],['after',after]]) {
  const hash=slot==='before'?base.hash:t.hash;
  camera.mountSlot(slot,$(slot),id+hash+framing,buildPreviewProject(p,framing,1));
  $(slot+'Link').href=buildStudioHref(p);
 }
 for(const [slot,trial,s] of [['old',base,rec.baseS],['current',t,run?run.s:t.s]]) {
  $(slot).replaceChildren(...['S '+fmt(s),'A '+fmt(trial.a),'A₆ '+fmt(trial.a6),
   fmt(trial.signals.living)+' лк'].map(v=>el('span',v)));
 }
 reportIssues(base,t,rows,rec,run);
 document.body.dataset.selection=[id,families[target],mode].join('/');
}
window.addEventListener('hashchange',()=>show(true));
show(true);
