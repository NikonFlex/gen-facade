const $=s=>document.getElementById(s);
const rows=await fetch('projects.json').then(r=>r.json());
if(rows[0].joint){
 const a=document.createElement('a');
 a.href='blind/';
 a.textContent='Угадать стиль →';
 a.className='quiz';
 document.querySelector('header span').replaceWith(a);
}
const level=r=>r.floors===1?'1 этаж':'2 этажа';
const roof=r=>r.roof;
const link=(url,caption)=>'<a target="_blank" rel="noopener" href="'+url+'">'+caption+'</a>';
const title=r=>r.id.slice(1)+' · '+r.label+' · '+level(r);
const option=r=>new Option(title(r),r.id);
rows.forEach(r=>$('home').add(option(r)));
const group=r=>[level(r),r.plan,roof(r),r.scheme,...(r.changed?['Новая раскладка']:[]),...(r.joint?.known?['Восстановлен свет']:[]),...(r.garage?['С гаражом']:[]),...(r.extraExit?['Выход в сад']:[])];
new Set(rows.flatMap(r=>group(r).slice(1))).forEach(v=>$('filter').add(new Option(v,v)));
let current;
function tiles(){
 const homes=rows.filter(r=>!$('filter').value||group(r).includes($('filter').value));
 $('all').innerHTML=homes.map(r=>`<a class="tile" href="#${r.id}" aria-current="${current===r}">
 <img src="${r.image}" alt="${r.label}" loading="lazy"><b>${title(r)}</b><span>${r.roof} · ${Math.round(r.area)} м²</span></a>`).join('');
}
function drawings(r,path){
 const tabs=[['floor1','Этаж 1'],...(r.floors===2?[['floor2','Этаж 2']]:[]),
  ['roof','Кровля'],['site','Участок'],['sheet','Фасады']];
 tabs.push(['before','Отбор 3.4']);
 if(r.joint)tabs.push(['first','Первая 3.5']);
 function choose(key){
  const long=['sheet','before','first'].includes(key);
  const a=path+key+'.svg';
  $('drawing').src=$('large').href=a;
  $('drawing').classList.toggle('long',long);
  $('drawing').alt=tabs.find(([k])=>k===key)[1];
  for(const btn of $('tabs').children)btn.className=btn.value===key?'active':'';
  const hints={roof:r.roofText,site:r.plot+' · '+r.garden+' · Соседи — '+r.neighbours+' · '+(r.garage?'Гараж · ':'')+'Путь к площадке '+r.lot.path.toFixed(1)+' м',
   sheet:'Все стены выбранного дома',first:'Первоначальная версия 3.5 до защиты света',before:'Та же планировка и крыша, прежний выбор из семи фасадов'};
  $('legend').textContent=hints[key]??'Синим показаны окна, оранжевым — наружные двери. Нажмите на план, чтобы увеличить.';
 }
 for(const [key,name] of tabs){
  const b=document.createElement('button');
  b.value=key;b.textContent=name;b.onclick=()=>choose(key);
  $('tabs').append(b);
 }
 choose('floor1');
}
function jointDescription(r){
 const {failures,light,rays,prior,source,losses,styleChange}=r.joint;
 const line=(label,arr)=>'<tr><td>'+label+'</td>'+arr.map(v=>'<td>'+v+'</td>').join('')+'</tr>';
 const contrast=styleChange?'Вместо стоек террасы применён настил. ':'';
 const details=r.evidence.house.map(id=>r.labels[id]).join(', ')||'Нет совпадений';
 return `<div class="notes"><div class="note"><h3>Окна и свет</h3><p>${r.facade}</p>
 <table><thead><tr><th>Отбор</th><th>3.4</th><th>3.5</th><th>Итог</th></tr></thead><tbody>
 ${line('Нарушения',failures)}${line('Мин. света, лк',light.map(x=>x.toFixed(1)))}${line('Лучи к спальням',rays)}
 </tbody></table>
 <p class="noteSmall">Три проверки учитывают отступы от углов, простенки и пропорции окон. Число комнат, где стало темнее, чем при отборе 3.4, — ${losses.light.length}.</p>
 <div class="links">${link(prior,'3.4 в 3D ↗')}${link(source,'Первая 3.5 в 3D ↗')}</div></div>
 <div class="note"><h3>Крыша и отделка</h3><p>${r.roofText} Основной материал — ${r.material.toLowerCase()}.</p>
 <p>${r.garage?'Гараж с воротами 2,86 м. Затенение гаражом не учитывалось.':'На участке открытая парковка.'}</p>
 <details><summary>Признаки профиля</summary><p>${contrast}Совпадения с рецептом дома — ${details}. Отдельно по саду — ${r.evidence.garden.length}. Название профиля отражает запрос.</p></details>
 <details><summary>Применено деталей — ${r.applied.length}</summary><p>${r.applied.map(k=>r.labels[k]).join(', ')}.</p>
 <p>Пропущены — ${r.skipped.map(k=>r.labels[k]).join(', ')||'нет'}.</p></details></div></div>`;
}
function description(r){
 if(r.joint)return jointDescription(r);
 const {noRooms,otherPlan,oldRoof}=r.comparison;
 const change=o=>o.error?'отказ · '+o.error:o.layout===r.comparison.final.layout?'проёмы совпали':'проёмы изменились';
 const evidence=r.evidence;
 const passed=[evidence.material?'материал':'',evidence.roof?'тип крыши':''].filter(Boolean);
 const ratio=([n,d])=>d?n+' из '+d:'нет пар';
 const delta=r.compare;
 const changes=delta?`<aside><b>Отбор 3.4 → 3.5</b>
 <p>Минимум света — ${delta.light.map(v=>v.toFixed(1)).join(' → ')} лк.
 Доля нарушений — ${delta.failure.map(v=>(v*100).toFixed(1)+'%').join(' → ')}.
 Лучи к спальням — ${delta.rays.join(' → ')}.</p>
 ${link(delta.href,'Вариант 3.4 в 3D ↗')}</aside>`:'';
 const note=r.garage?'Гараж с воротами 2,86 м и боковой дверью. В расчёте света и обзора тень гаража не учтена.':'Открытая парковка.';
 return `<div class="notes"><div class="note"><h3>План и проёмы</h3>
 <p>${r.facade}</p>${changes}<details><summary>Как повлияли правила</summary>
 <p>Без привязки к комнатам — ${noRooms.error??(noRooms.conflicts.length+' конфликтов из '+noRooms.openings)}. В итоге — 0 из ${r.openings}. Другая планировка — ${change(otherPlan)}. Крыша 3.4 — ${change(oldRoof)}.</p>
 <p>Отбор фасадов 3.5 ${r.changed?'изменил':'сохранил'} проёмы относительно 3.4. Проверки пройдены по отступам у ${ratio(r.quality.corner)} окон, по простенкам — ${ratio(r.quality.pier)}, по пропорциям — ${ratio(r.quality.aspect)}.</p></details></div>
 <div class="note"><h3>Крыша и участок</h3><p>${r.roofText} Участок «${r.plot}», сад «${r.garden}». ${note}</p>
 <details><summary>Признаки профиля</summary><p>Основная отделка — ${r.material.toLowerCase()}. Совпадение с рецептом — ${passed.join(' и ')||'0 из 2 признаков'}. Детали дома из рецепта — ${evidence.house.map(k=>r.labels[k]).join(', ')||'нет'}. Отдельно совпадений по саду — ${evidence.garden.length}.</p></details>
 <details><summary>Детали · применено ${r.applied.length}, пропущено ${r.skipped.length}</summary><p>${r.applied.map(k=>r.labels[k]).join(', ')}.</p><p>Пропущены — ${r.skipped.map(k=>r.labels[k]).join(', ')||'нет'}.</p></details></div></div>`;
}
function show(){
 const r=current=rows.find(v=>v.id===location.hash.slice(1))??rows[0];
 const path='houses/'+r.id+'/';
 $('home').value=r.id;
 $('open').href=r.href;
 $('focus').innerHTML=`<div class="hero"><div><a target="_blank" rel="noopener" href="${r.href}"><img alt="${r.label}" src="${r.image}"></a>
 <div class="info"><small>Дом ${r.id.slice(1)} / 48 · ${level(r)} · ${r.scheme}</small><h1>${r.label}</h1>
 <a class="pair" href="#${rows[rows.indexOf(r)^1].id}">Этот профиль · ${r.floors===1?"2 этажа":"1 этаж"} →</a><p>${r.plan} · ${r.width} × ${r.depth} м · ${Math.round(r.area)} м² по контуру · ${r.windows} окон</p></div></div>
 <div><div class="tabs" id="tabs"></div><a id="large" target="_blank" rel="noopener"><img id="drawing" alt=""></a><p id="legend"></p></div></div>
 ${description(r)}
 <div class="links">${[['sheet.svg','Лист SVG'],['plan.json','План JSON'],['project.yaml','Проект YAML'],['project.g1','G1'],['project.json','Проект JSON'],['audit.json','Сравнение правил']].map(([file,name])=>link(path+file,name)).join('')}</div>`;
 drawings(r,path);
 restore(r);
 tiles();
 window.scrollTo(0,0);
}
function move(step){location.hash=rows[(rows.indexOf(current)+rows.length+step)%rows.length].id}
$('filter').onchange=tiles;
$('home').onchange=e=>location.hash=e.target.value;
$('prev').onclick=()=>move(-1);
$('next').onclick=()=>move(1);
window.onhashchange=show;
window.onkeydown=e=>{
 if(['INPUT','SELECT'].includes(e.target.tagName))return;
 if(e.key==='ArrowRight')move(1);
 if(e.key==='ArrowLeft')move(-1);
};
$('all').onclick=e=>{if(e.target.closest('a')?.hash==='#'+current.id)window.scrollTo(0,0)};
const notes=new Map(),storage='gf35.feedback';
function restore(r){
 const item=notes.get(r.hash);
 $('mark').value=item?.mark??'';
 $('comment').value=item?.comment??'';
 $('status').textContent='Отметок в браузере — '+notes.size;
}
function save(){
 const mark=$('mark').value,comment=$('comment').value,{hash,id}=current;
 if(!mark&&!comment.trim())notes.delete(hash);
 else notes.set(hash,{hash,id,mark,comment});
 $('status').textContent='Отметок в браузере — '+notes.size;
 try{localStorage.setItem(storage,JSON.stringify([...notes.values()]))}
 catch{$('status').textContent='Скачайте отметки до закрытия страницы'}
}
function review(){
 try{
  for(const item of JSON.parse(localStorage.getItem(storage)??'[]'))
   if(rows.some(r=>r.id===item.id&&r.hash===item.hash))notes.set(item.hash,item);
 }catch{notes.clear()}
 $('mark').onchange=$('comment').oninput=save;
 $('download').onclick=()=>{
  const a=document.createElement('a');
  a.download='genfacade-35.json';
  a.href='data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify([...notes.values()],null,2));
  a.click();
 };
}
review();show();
