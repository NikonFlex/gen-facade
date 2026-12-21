import {generate,elevation21,sheet} from './synth/core.mjs';
import {check31} from './synth/check31.mjs';
import {link25} from './synth/project25.mjs';
import {facade,measureWall} from './facade32.mjs';
import {choose,control,rowsOf} from './control32.mjs';

const $=id=>document.getElementById(id);
const read=name=>fetch(name+'.json').then(r=>r.json());
const [lib,{projects,examples,summary}]=await Promise.all([read('catalog'),read('index')]);
const names={wall:'Весь фасад',1:'Одиночное',2:'Пара',3:'Тройка',axis:'Общая ось'};
const outcomes={limit:'Превышен предел',moved:'Сдвиг выполнен',already:'Уже выполнено',conflict:'Не хватает места',
 rejected:'Отказ при сборке',na:'Запрос неприменим'};
const metres=x=>x.toFixed(3).replace('.',',')+' м';
const current=id=>Number($(id).value);
function options(id,values,value){
 $(id).replaceChildren(...values.map(([key,label])=>new Option(label,key)));
 if(values.some(([key])=>key===value))$(id).value=value;
}
const index=(x,i)=>[i,i+1];
const row=(h,q,add=0)=>rowsOf(h).find(r=>r.wall===q.wall&&r.floor===q.floor+add);
let homes,project,base,k=2,version=0;
function download(id,body,type){
 const a=$(id);
 if(a.href)URL.revokeObjectURL(a.href);
 a.href=URL.createObjectURL(new Blob([body],{type}));
 a.download=['gf32',current('style'),current('id'),k].join('-')+'.'+id;
}
function show(id,label,h,q){
 const r=row(h,q),top=row(h,q,1);
 const wall=k==='wall',metrics=wall?measureWall(h,q.wall):null;
 const boxes=wall?rowsOf(h).filter(t=>t.wall===q.wall).flatMap(t=>t.boxes):k==='axis'?[r.boxes[q.start],top?.boxes[q.upper]].filter(Boolean):r.boxes.slice(q.start,q.start+k);
 const reference=wall&&q.mirror?'<path d="M'+metrics.centre+' '+(-h.c.floors*h.c.level)+'V0" stroke="#61ecd6" stroke-width=".046" stroke-dasharray=".22 .08"/>':'';
 const marks=reference+boxes.map(b=>{
  const y=-b.t-.055,height=b.t-b.b+.11;
  return '<rect x="'+(b.left-.055)+'" y="'+y+'" width="'+(b.width+.11)+'" height="'+height+
   '" stroke="#d95a16" stroke-width=".065" fill="#ffb24c" fill-opacity=".12"/>'+
   '<path d="M'+b.axis+' '+(-h.c.floors*h.c.level-.1)+'V0" stroke="#dc4f0e" stroke-width=".036" stroke-dasharray=".11 .065"/>';
 }).join('');
 const svg=elevation21(h,h.walls[q.wall]);
 $(id).src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent($('overlay').checked?svg.replace('</svg>',marks+'</svg>'):svg);
 if(wall){
  const {matched,total,windows,mirrorError}=metrics;
  const axes=total?'Общие оси　'+matched+' из '+total+'　·　Без пары　'+(windows-2*matched):'Окна на одном этаже';
  $(label).textContent=axes+'　·　Отклонение от симметрии　'+metres(mirrorError);
  return;
 }
 const gaps=r.gaps.map(g=>g===null?'разрыв':metres(g)).join(' · ');
 $(label).textContent=k==='axis'?(boxes.length===2?'Расхождение осей　'+metres(Math.abs(boxes[0].axis-boxes[1].axis)):'Нет второго ряда'):
  'Группы　'+r.sizes.join(' + ')+(gaps?'　/　Зазоры　'+gaps:'');
}
function render(){
 const q={wall:current('wall'),floor:current('floor'),start:current('start'),k};
 if(k==='axis')q.upper=current('upper');
 for(const b of $('modes').children)b.setAttribute('aria-pressed',String(b.value===String(k)));
 const whole=k==='wall';
 q.limit=current('limit');
 q.mirror=$('mirror').checked;
 const result=(whole?facade:control)(lib,project.input,base,q),{h,input,status,reason}=result;
 const entrance=base.walls[q.wall].openings.some(o=>o.kind==='entry');
 $('symmetry').textContent='Симметрия относительно '+(entrance?'входа':'середины стены');
 $('moves').replaceChildren();
 $('moves').hidden=!whole||status!=='moved';
 if(whole&&status==='moved')for(const r of rowsOf(base).filter(t=>t.wall===q.wall)){
  for(const [i,b] of r.boxes.entries()){
   const dx=h.walls[q.wall].openings[b.voidId].u-b.axis;
   if(Math.abs(dx)<1e-8)continue;
   const cell=document.createElement('span');
   cell.textContent='Этаж '+(r.floor+1)+' · окно '+(i+1)+(dx>0?' → ':' ← ')+metres(Math.abs(dx));
   $('moves').append(cell);
  }
 }
 const failed=!!reason;
 $('title').textContent=failed?'Без изменений':names[k];
 $('info').className=failed?'warn':'';
 $('info').textContent=outcomes[status]+(failed?' · '+reason+'. Оставлен исходный дом.':
  status==='moved'?' · Перемещено окон — '+result.count+'. Максимальный сдвиг — '+metres(result.shift)+'.':' · Сдвиг не требуется.');
 $('delta').textContent='02　/　'+(status==='moved'?'fixed':'regular');
 $('meta').textContent='Стена '+metres(base.walls[q.wall].length)+'　·　Окон в доме — '+check31(h).windows;
 show('base','left',base,q);
 show('next','right',h,q);
 const saved={...project,input};
 $('studio').href='https://nikusya-vps--8831.getbb.app/'+link25(saved);
 $('export').textContent=status==='moved'?'Экспортируется изменённый дом':'Экспортируется исходный дом';
 download('svg',sheet(h),'image/svg+xml');
 download('json',JSON.stringify(saved,null,2),'application/json');
}
function select(q={}){
 const rows=rowsOf(base).filter(r=>r.boxes.length);
 const walls=[...new Set(rows.map(r=>r.wall))];
 options('wall',walls.map(i=>[i,i?i+1:'1 · Вход']),q.wall);
 const levels=rows.filter(r=>r.wall===current('wall'));
 options('floor',levels.map(r=>[r.floor,r.floor+1]),q.floor);
 const r=levels.find(r=>r.floor===current('floor'));
 options('start',r.boxes.map(index),q.start);
 const upper=levels.find(t=>t.floor===r.floor+1);
 options('upper',upper?upper.boxes.map(index):[[-1,'Нет']],q.upper);
 $('upper').parentElement.hidden=k!=='axis';
 for(const key of ['start','floor'])$(key).parentElement.hidden=k==='wall';
 for(const key of ['mirrorLabel','cap'])$(key).hidden=k!=='wall';
 render();
}
function automatic(){
 const q=k==='wall'?{wall:0}:choose(base,k);
 select(q??{});
}
function changeHouse(q){
 project=homes.find(r=>r.id===current('id')).project;
 base=generate(lib,project.input);
 if(q)select(q);
 else automatic();
}
async function load(style,id,q){
 const ticket=++version;
 $('style').value=style;
 const data=await read('style-'+style);
 if(ticket!==version)return;
 homes=data;
 options('id',data.map(r=>[r.id,r.id]),id);
 changeHouse(q);
}
function example(i){
 const e=examples[i];
 if(e.k==='wall'){
  $('mirror').checked=true;
  $('limit').value='.5';
 }
 k=e.k;
 $('examples').value=i;
 return load(e.style,e.id,e.q);
}
options('style',projects.map(p=>[p.style,p.style+' · '+p.label]));
examples.push({style:1,id:1,k:'wall',status:'moved',q:{wall:0}});
options('examples',[['','Выбрать пример…'],...examples.map((e,i)=>[i,names[e.k]+' · '+outcomes[e.status]])]);
for(const r of summary){
 const tr=$('results').insertRow();
 for(const x of [names[r.k],r.na,r.already,r.moved,r.rejected+r.conflict,r.median===null?'—':metres(r.median)])tr.insertCell().textContent=x;
}
for(const r of [{k:'wall'},...summary]){
 const b=document.createElement('button');
 b.textContent=names[r.k];b.value=r.k;
 b.onclick=()=>{
  k=r.k;
  $('examples').value='';
  const q={wall:current('wall'),floor:current('floor'),start:current('start')};
  if(k==='axis'&&!row(base,q,1)?.boxes.length)return automatic();
  select(q);
 };
 $('modes').append(b);
}
$('examples').onchange=e=>{if(e.target.value!=='')example(current('examples'))};
$('controls').onchange=e=>{
 $('examples').value='';
 switch(e.target.id){
  case 'style':return load(current('style'));
  case 'id':return changeHouse();
  case 'wall':return select({wall:current('wall')});
  case 'floor':return select({wall:current('wall'),floor:current('floor')});
  default:render();
 }
};
$('overlay').onchange=render;
$('mirror').onchange=()=>{$('examples').value='';render()};
await example(examples.length-1);
const report=await read('facade');
for(const [id,title] of [['base','Исходный дом'],['single','Одна ось'],['axes','Все оси'],['wall','Все оси и симметрия']]){
 const r=report.both[id],tr=$('wallResults').insertRow();
 for(const x of [title,r.matched,r.covered,r.full])tr.insertCell().textContent=x;
}
$('comparison').hidden=false;
