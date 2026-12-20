import {homes} from './volumes.mjs';
import {variants,profile,labels} from './d36.mjs';
import {series,rowLabels,observe,diagnose,targets} from './d36_rows.mjs';
import {levels,plan,sheets,mostChanged} from './d36_drawing.mjs';
import {views,cameraView,studio,faceView} from './d36_camera.mjs';

const $=id=>document.getElementById(id);
const names={...labels,...rowLabels},both=['a','b'];
const rowViews=[...views,"Без деревьев"];
const factor={
 source:'Верх окон на 2,55 м от пола.',
 center:'Центры обычных окон на 1,50 м.',
 bottom:'Низ обычных окон на 0,32 м.',
 free:'Верх обычных окон чередуется между 2,45 и 2,80 м.',
 sparse:'Меньше вертикальных стоек.',dense:'Больше вертикальных стоек.',
 chalk:'Светлые стены с сохранением фактуры.',timber:'Тёмные стены с сохранением фактуры.'
};
const hints=['','Длинная стена мастерской слева','Задняя стена дома за двором',
 'Низкое крыло слева','Второй этаж под красным фронтоном','Верхний этаж над проходом'];
const state={home:homes[0],local:true,view:5,white:false,live:false,level:0};
let models,pair,mark,pose,scenes;
function buttons(id,items,action,active){
 const list=items.map((label,i)=>{
  const b=document.createElement('button');
  b.textContent=label;
  b.setAttribute('aria-pressed',active===i);
  b.onclick=()=>action(i);
  return b;
 });
 $(id).replaceChildren(...list);
}
function src(id,k,n,w=false){
 const name=[id,k,Number(w),n].join('-');
 return window.photos?.[name]||'views/'+name+'.webp';
}
function houses(){
 buttons('houses',homes.map(h=>h.name),i=>choose(homes[i],state.local),state.home.id-1);
 [...$('houses').children].forEach((b,i)=>{
  const img=document.createElement('img'),label=document.createElement('span');
  img.src=src(i+1,'source',0);
  img.alt='';
  label.textContent=b.textContent;
  b.replaceChildren(img,label);
  if(i===state.home.id-1)requestAnimationFrame(()=>{const n=$('houses');n.scrollLeft=b.offsetLeft-n.offsetLeft-(n.clientWidth-b.clientWidth)/2});
 });
}
function choose(h,local){
 state.home=h;
 state.local=local&&!!targets[h.id];
 state.white=false;
 state.view=state.local?7:0;
 state.level=state.local&&[4,5].includes(h.id)?3.2:0;
 state.live=false;
 models=state.local?series(h):variants(h);
 houses();
 buttons('series',['Один ряд','Весь дом'],i=>choose(h,i===0),state.local?0:1);
 $('series').firstChild.disabled=h.id===6;
 $('tag').textContent='0'+h.id+'　 /　 '+h.tag;
 $('title').textContent=h.name;
 $('intro').textContent=state.local?hints[h.id]+'. В одном ряду меняется высота установки окон. Размеры каждого окна и средняя отметка центров одинаковы у трёх версий.':
  (h.id===6?'У этого дома нет ряда из трёх обычных окон. ':'')+'Сравните восемь решений на одном плане. Оси, ширины и площадь проёмов сохраняются. Высокие подоконники остаются на месте.';
 for(const side of both){
  $(side).replaceChildren(...Object.keys(models).map(k=>new Option(names[k],k)));
  $(side).onchange=compare;
 }
 $('b').selectedIndex=state.local?2:1;
 compare();
}
function compare(){
 pair=both.map(side=>models[$(side).value]);
 mark=mostChanged(...pair);
 const [i,j]=mark;
 const block=pair[0].parts[i];
 const base=block.rows[j].every(o=>o[2]>=3.2)?3.2:0;
 state.level=state.local&&state.home.id===4?3.2:block.y+base;
 const all=sheets(pair[0]);
 $('face').replaceChildren(...all.filter(s=>s.count).map(s=>new Option(s.name,[s.i,s.j])));
 $('face').value=mark.join();
 const color=both.some(side=>['chalk','timber'].includes($(side).value));
 if(color)state.white=false;
 $('gray').disabled=color;
 text();
 cards();
 drawings();
 scene();
}
function text(){
 const {home:h,local}=state;
 $('question').textContent=local?'Какая линия объединяет окна?':'Что меняется при том же плане?';
 $('where').textContent=local?'Измеряем разброс отметок в ряду. Ноль означает совпадение. Этот признак сам по себе не определяет лучший вариант.':
  both.map((s,i)=>(i?'Б. ':'А. ')+factor[$(s).value]).join(' ');
 const values=pair.map(x=>profile(h,x));
 const rows=[['Площадь оконных проёмов, м²',...values.map(v=>v.area.toFixed(2).replace('.',','))]];
 if(local){
  const res=pair.map(x=>diagnose(observe(x,targets[h.id])));
  for(const [key,name] of Object.entries(rowLabels))rows.push([name+', разброс в мм',...res.map(r=>r[key])]);
 }else{
  rows.push(['Вертикальные стойки окон',...values.map(v=>v.divisions)]);
  rows.push(['Средний сдвиг кромок от D35, мм',...values.map(v=>v.shift)]);
  for(const [k,part] of [['top','верха'],['center','центра'],['bottom','низа']])
   rows.push(['Разброс '+part+' по уровням, мм',...values.map(v=>v[k])]);
  if(values.some(v=>v.tone!=='original'))rows.push(['Тона стен',...values.map(v=>v.tone==='original'?'Исходные':
   v.tone.split('/').map(c=>'<span style="color:'+c+';text-shadow:0 0 1px #222" title="'+c+'">■</span>').join(' '))]);
 }
 $('metrics').innerHTML='<tr><th>Измерение</th><th>А</th><th>Б</th></tr>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('');
}
function cards(){
 const keys=both.map(s=>$(s).value);
 const family=k=>['chalk','timber'].includes(k)?'33':['dense','sparse'].includes(k)?'30':'02';
 const topics={
  '02':'Верх и низ окон. Сравните кромки в ряду на отмеченной стене. Назначение комнат неизвестно.',
  '30':'Деление окон. Сравните число вертикальных стоек при той же ширине. Способ открывания не задан.',
  '33':'Цвет стены и крыши. Крыша и освещение одинаковы. Реальные образцы материалов не проверялись.'
 };
 if(!state.local)topics['02']='Верх и низ окон. В таблице показан средний разброс по уровням. Он может объединять разные стены. Назначение комнат неизвестно.';
 const ids=[...new Set(keys.filter(k=>k!=='source').map(family))];
 if(!ids.length)ids.push('02');
 const note=ids.length>1?'Здесь меняются сразу два признака. Для сравнения одного выберите «Общий верх» с одной стороны. ':'';
 $('cards').textContent=note+ids.map(id=>'№ '+id+' · '+topics[id]).join(' ');
}
function drawings(){
 const h=state.home,ys=levels(h);
 buttons('levels',ys.map(y=>y?'+'+y.toFixed(2).replace('.',',')+' м':'±0,00 м'),i=>{
  state.level=ys[i];drawings();
 },ys.indexOf(state.level));
 $('plan').innerHTML=plan(h,state.level,mark);
 const diagrams=pair.map((x,k)=>sheets(x,$(both[k]).value).find(s=>s.i===mark[0]&&s.j===mark[1]).svg);
 $('drawing').innerHTML=diagrams.map((s,i)=>s.replace('Объём',(i?'Б · ':'А · ')+'Объём')).join('');
 $('detail').textContent='Схема стены до карниза, без отделки. Оранжевым на плане выделена выбранная грань на её уровне. На разрезе плана показаны проёмы на высоте 1,6 м.';
 if(diagrams[0].includes('data-guide'))$('detail').textContent+=' Пунктир отмечает линию выравнивания.';
 $('svg').onclick=()=>saveDrawing(diagrams);
}
function saveDrawing(diagrams){
 const content='<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="700">'+diagrams.map((s,i)=>
  s.replace('<svg ','<svg x="'+(i*800)+'" width="800" height="700" ').replace('Объём',(i?'Б · ':'А · ')+'Объём')).join('')+'</svg>';
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob([content],{type:'image/svg+xml'}));
 link.download='D36-'+state.home.id+'-'+$('a').value+'-'+$('b').value+'-'+mark.join('-')+'.svg';
 link.click();
 setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}
function draw(){
 if(!state.live)return;
 scenes.forEach((s,i)=>{
  const c=$('c'+both[i]);
  s.draw(pose,Math.round(c.clientWidth*1.35),Math.round(c.clientHeight*1.35));
 });
}
function scene(){
 if(state.live){
  try{
   scenes??=both.map(s=>studio($('c'+s)));
   scenes.forEach((s,i)=>s.set(pair[i],state.white,state.view===7));
  }catch{
   state.live=false;
   $('live').disabled=true;
   $('live').textContent='3D недоступно';
  }
 }
 for(const s of both){
  $('glb'+s).href='glb/'+state.home.id+'-'+$(s).value+'.glb';
  $('glb'+s).hidden=!!window.photos;
  $('c'+s).hidden=!state.live;
  $('i'+s).hidden=state.live;
 }
 $('minus').hidden=$('plus').hidden=!state.live;
 if(!$('live').disabled)$('live').textContent=state.live?'К снимкам':'Вращать 3D';
 $('gray').setAttribute('aria-pressed',state.white);
 switchView(state.view);
}
function switchView(i){
 const refresh=state.live&&((state.view===7)!==(i===7));
 state.view=i;
 if(refresh)scenes.forEach((s,j)=>s.set(pair[j],state.white,i===7));
 pose=[...cameraView(state.home,i),1];
 buttons('views',state.local?rowViews:views,switchView,i);
 for(const side of both)$('i'+side).src=src(state.home.id,$(side).value,i,state.white);
 const same=$('a').value===$('b').value;
 const key=[state.home.id,$('a').value,$('b').value,Number(state.white)].join('-');
 const blank=window.blanks.includes(key+'-'+i)||i===6;
 const preferred=views[window.defaults[key]??0];
 const hidden=state.local&&i!==faceView[state.home.id]&&i!==7;
 $('notice').textContent=same?'Выбраны одинаковые версии.':state.live?'Потяните один из видов для совместного вращения.':
  blank?'На этом виде правка может быть скрыта. Сравните с видом «'+preferred+'».':
  hidden?'Ряд может быть скрыт. Для прямого вида выберите «'+rowViews[7]+'».':
  'Камера и освещение одинаковы. Попробуйте переключить ракурс.';
 draw();
}
function zoom(step){pose[2]=Math.min(3,Math.max(.7,pose[2]*step));draw()}
function drag(c){
 let last;
 c.onpointerdown=e=>{c.setPointerCapture(e.pointerId);last=e};
 c.onlostpointercapture=()=>{last=null};
 c.onpointermove=e=>{
  if(last?.pointerId!==e.pointerId)return;
  pose[0]-=.009*(e.clientX-last.clientX);
  pose[1]=Math.min(1.569,Math.max(.001,pose[1]+.008*(e.clientY-last.clientY)));
  last=e;
  draw();
 };
}
$('face').onchange=()=>{mark=$('face').value.split(',').map(Number);drawings()};
$('live').onclick=()=>{state.live=!state.live;scene()};
$('gray').onclick=()=>{state.white=!state.white;scene()};
$('plus').onclick=()=>zoom(1.16);
$('minus').onclick=()=>zoom(1/1.16);
for(const s of both)drag($('c'+s));
if(window.photos)$('vote').hidden=true;
choose(homes[0],true);
new ResizeObserver(draw).observe($('ca'));
