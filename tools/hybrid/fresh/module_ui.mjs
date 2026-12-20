import {blocks,metric} from './module_grid.mjs';
import {mount} from './module_scene.mjs';
const $=id=>document.getElementById(id);
const fmt=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:2});
const names={top:'Верх плана',bottom:'Низ плана',left:'Левый торец',right:'Правый торец'};
const types={panel:'Заливка стены',gap:'Заливки нет',unknown:'Не определено'};
const scale=$('scale');
function metrics(data){
 const m=metric(data,scale.value),u=m.unit;
 const values=['Шаг <b>'+fmt(m.step)+' '+(scale.value==='none'?'модуль':'м')+'</b>',
  'Длина и ширина по осям<br><b>'+fmt(m.x)+' × '+fmt(m.y)+' '+u+'</b>',
  'Высота в разрезе <b>'+fmt(m.z)+' '+u+'</b>'];
 if(scale.value!=='none')values.push('Площадь по осям <b>'+fmt(m.area)+' м²</b>');
 $('values').innerHTML=values.join('<br>');
 $('card').textContent={
  none:'На разрезе 37 элементов перекрытия. Каждая вторая отметка совпадает с осью на плане с погрешностью до 2,5 пикселя из 63 на шаг.',
  standard:'Шаг 1,24 м приведён в статье для системы UBUILD в целом. Авторы допускают другие размеры. Разница с упомянутыми 130 м² требует проверки.',
  nominal:'Расчёт при условии, что все 130 м² относятся к прямоугольнику между осями. В статье способ подсчёта площади не указан.'
 }[scale.value];
}
function overlay(cells,selected,data,hide){
 const items=cells.map(c=>{
  const [x,y,w,h]=c.rect;
  const color=c.id===selected.id?'#ef4018':{panel:'#d5882a',gap:'#286e7b',unknown:'#959590'}[c.type];
  return `<rect data-id="${c.id}" x="${x}" y="${y}" width="${w}" height="${h}" fill="${color}" fill-opacity="${hide?0:.28}" stroke="${color}" stroke-width="${hide?0:c.id===selected.id?6:1}"/>`;
 });
 if(!hide&&selected.horizontal){
  const i=selected.i*2,[a,,b]=data.beam.axes.slice(i,i+3);
  items.push(`<rect x="${a}" y="327" width="${b-a}" height="159" stroke="#ef4018" stroke-width="4" fill="#ef4018" fill-opacity=".09"/>`);
 }
 $('markers').innerHTML=items.join('');
}
async function start(){
 const data=await(await fetch('ramirans.json')).json();
 const cells=blocks(data);
 const source=await(await fetch('ramirans.jpg')).arrayBuffer();
 const digest=await crypto.subtle.digest('SHA-256',source);
 if([...new Uint8Array(digest)].map(n=>n.toString(16).padStart(2,'0')).join('')!==data.jpeg)
  throw Error('Не совпадает иллюстрация');
 const img=URL.createObjectURL(new Blob([source],{type:'image/jpeg'}));
 $('source').innerHTML=`<svg role="img" aria-label="Рисунок 10, план и разрез" viewBox="0 0 1464 715"><image href="${img}" width="1464" height="715"/><g id="markers"></g></svg>`;
 let cell=cells.find(c=>c.id==='bottom4'),hide=false,show=()=>{};
 function select(id,side){
  cell=cells.find(c=>c.id===id);
  show(id,side);
  overlay(cells,cell,data,hide);
  const viewport=$('source'),box=viewport.getBoundingClientRect();
  const marker=$('markers').querySelector('[data-id="'+cell.id+'"]').getBoundingClientRect();
  if(marker.left<box.left||marker.right>box.right)
   viewport.scrollLeft+=(marker.left+marker.right-box.left-box.right)/2;
  $('read').textContent=`${names[cell.side]} · участок ${cell.i+1} · ${types[cell.type]}. `+
   (cell.horizontal?'Рамка на разрезе отмечает ту же ось по длине. Заполнение может быть на другой стене.':'Продольный разрез не раскрывает торец.');
 }
 try{show=mount($('scene'),data.relative_clear_height,cells,select)}
 catch{$('scene').innerHTML='<p>3D недоступно. Разбор плана работает ниже.</p>'}
 $('source').onclick=e=>{if(e.target.dataset.id)select(e.target.dataset.id)};
 $('before').onclick=()=>select(cells[(cells.indexOf(cell)+cells.length-1)%cells.length].id);
 $('next').onclick=()=>select(cells[(cells.indexOf(cell)+1)%cells.length].id);
 $('face').onclick=()=>select(cell.id,cell.side);
 $('reset').onclick=()=>select(cell.id,'home');
 $('hide').onclick=()=>{
  hide=!hide;$('hide').setAttribute('aria-pressed',String(hide));
  $('hide').textContent=hide?'Показать разметку':'Скрыть разметку';
  select(cell.id);
 };
 scale.onchange=()=>metrics(data);
 metrics(data);select(cell.id);
}
start().catch(e=>{$('error').textContent=e.message});
