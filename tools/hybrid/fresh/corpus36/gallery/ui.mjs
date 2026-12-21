import {names,size} from './names.mjs';
const atlas=document.documentElement.hasAttribute('data-plans');
const $=id=>document.getElementById(id);
const rows=await fetch('projects.json').then(r=>r.json());
const level=r=>r.floors===1?'1 этаж':'2 этажа';
const part=r=>r.split==='train'?'Обучение':'Проверка';
const title=r=>r.id.slice(1)+' · '+(atlas?names[r.outline]+' · ':'')+r.label;
const metric=n=>n.toLocaleString('ru-RU',{maximumFractionDigits:1});
const format=r=>[part(r),level(r),names[r.outline],r.roof,...(r.design&&r.width<=8?['Компактные']:[]),...(r.garage?['С гаражом']:[])];
function link(parent,path,text){
 const a=document.createElement('a');
 a.href=path;a.textContent=text;a.target='_blank';a.rel='noopener';$(parent).append(a);
}
const count=rows.filter(r=>r.split==='train').length;
$('counts').textContent='Обучение — '+count+'   /   Проверка — '+(rows.length-count);
for(const r of rows)$('home').add(new Option(title(r)+' · '+level(r),r.id));
$('filter').add(new Option('Все проекты',''));
for(const f of new Set(rows.flatMap(format)))$('filter').add(new Option(f,f));
let current,tab='floor1';
function cards(){
 $('cards').replaceChildren();
 for(const r of rows.filter(r=>!$('filter').value||format(r).includes($('filter').value))){
  const tile=document.createElement('a');
  tile.className='tile';tile.href='#'+r.id;tile.setAttribute('aria-current',String(r===current));
  const img=new Image();img.loading='lazy';img.src=r.image;img.alt=title(r);
  const b=document.createElement('b'),span=document.createElement('span');
  b.textContent=title(r);span.textContent=(atlas?size(r)+' · ':'')+level(r)+' · '+part(r);
  tile.append(img,b,span);$('cards').append(tile);
  tile.onclick=()=>window.scrollTo(0,0);
 }
}
function drawings(r,root){
 const options={floor1:['Этаж 1',(atlas?size(r)+' · ':'')+r.scheme],...(r.floors===2?{floor2:['Этаж 2','Верхние окна входят в ответ модели']}:{}) ,
  site:['Участок',r.plot+' · Соседи — '+r.neighbours+(r.garage?' · Гараж':'')],
  roof:['Крыша',r.roof],sheet:['Фасады','Пересобранный проект студии'],before:r.design?['Свободный вариант','Тот же план и композиция до подбора типоразмеров и деталей']:[atlas?'До привязки':'Исходник 3.5','До привязки окон к сетке'],
  genplan:['План SVG','Внешние стены и проёмы первого этажа'],target:['Цель шага 4','Разметка стен до карниза. Крышу достраивает код.']};
 function select(key){
  tab=key;
  $('sheet').src=$('full').href=$('save').href=root+key+'.svg';
  [$('sheet').alt,$('hint').textContent]=options[key];
  for(const b of $('tabs').children)b.setAttribute('aria-pressed',String(b.value===key));
 }
 $('tabs').replaceChildren();
 for(const [k,[name]] of Object.entries(options)){
  const b=document.createElement('button');b.value=k;b.textContent=name;
  b.onclick=()=>select(k);$('tabs').append(b);
 }
 select(options[tab]?tab:'floor1');
}
function details(r,root){
 const a=r.modes.blind,b=r.modes.with_openings,delta=r.design??r,l=delta.light;
 $('request').textContent=r.text.request;
 $('masks').textContent='В глухом режиме задан только вход ('+a.tokens+' токенов на пример). В режиме с планом задано проёмов — '+b.given+' ('+b.tokens+' токенов). В ответе проёмов на всех этажах — '+r.openings+'.';
 $('cost').textContent='Минимум света по дому — '+metric(l.before)+' → '+metric(l.after)+' лк. Стало темнее в '+l.lower+' из '+l.points+' точек. Потеряно пар окон на общей оси — '+delta.lost+' из '+delta.pairs+'.'+
  (r.roof_error_m>1e-6?' Расхождение верхней линии стен у проекции крыши до '+metric(r.roof_error_m)+' м.':'');
 for(const id of ['source','params','tokens'])$(id).replaceChildren();
 link('params',root+'step1.json','Запись шага 1');
 link('params',root+'patch.p1','Короткая запись P1');
 link('tokens',root+'blind.txt','Глухой режим ↗');
 link('tokens',root+'with_openings.txt','С проёмами ↗');
 link('tokens','synthetic/'+r.id+'.json','Sample');
 link('source',root+'project.yaml','Проект YAML');
 if(r.design){
  $('cost').textContent+=' Деталей добавлено — '+delta.added.length+', убрано — '+delta.removed.length+'.';
  link('source',root+'design.json','Подбор окон');
 }
 link('source',root+'changes.json',r.design?'Проверка экспорта':'Изменения окон');
 link('source',root+'labels.json','Проверки');
 $('yaml').textContent='';
 fetch(root+'patch.yaml').then(x=>x.text()).then(text=>{if(r===current)$('yaml').textContent=text;});
}
function show(){
 const r=rows.find(v=>v.id===location.hash.slice(1))??rows[0],root='houses/'+r.id+'/';
 current=r;$('home').value=r.id;$('open').href=r.href;
 $('photo').src=r.image;$('split').textContent=part(r);
 $('name').textContent=level(r)+' · '+metric(r.area)+' м² · '+r.roof;
 cards();drawings(r,root);details(r,root);
}
function advance(n){location.hash=rows[(rows.indexOf(current)+n+rows.length)%rows.length].id;}
$('next').onclick=()=>advance(1);$('back').onclick=()=>advance(-1);
$('filter').onchange=cards;$('home').onchange=()=>{location.hash=$('home').value;};
window.addEventListener('hashchange',show);show();
