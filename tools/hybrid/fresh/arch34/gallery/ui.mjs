const $=s=>document.getElementById(s);
const rows=await fetch('projects.json').then(r=>r.json());
const num=n=>String(n).padStart(2,'0');
const level=r=>r.floors===1?'1 этаж':'2 этажа';
const roof=r=>r.form==='compound'?'Составная вальмовая':r.roof;
const link=(url,caption)=>'<a target="_blank" rel="noopener" href="'+url+'">'+caption+'</a>';
const title=r=>num(r.style)+' · '+r.label;
const option=r=>new Option(title(r),r.id);
rows.forEach(r=>$('home').add(option(r)));
const group=r=>[level(r),r.plan,roof(r)];
new Set(rows.flatMap(r=>group(r).slice(1))).forEach(v=>$('filter').add(new Option(v,v)));
let current;
function tiles(){
 const homes=rows.filter(r=>!$('filter').value||group(r).includes($('filter').value));
 $('all').innerHTML=homes.map(r=>`<a class="tile" href="#${r.id}" aria-current="${current===r}">
 <img src="${r.image}" alt="${r.label}" loading="lazy"><b>${title(r)}</b><span>${level(r)} · ${Math.round(r.area)} м²</span></a>`).join('');
}
function drawings(r,path){
 const tabs=[['floor1','Этаж 1'],...(r.floors===2?[['floor2','Этаж 2']]:[]),
  ['roof','Кровля'],['site','Участок'],['sheet','Фасады']];
 if(!r.comparison.original.error)tabs.push(['before','До']);
 function choose(key){
  const long=['sheet','before'].includes(key);
  const a=path+key+'.svg';
  $('drawing').src=$('large').href=a;
  $('drawing').classList.toggle('long',long);
  $('drawing').alt=tabs.find(([k])=>k===key)[1];
  for(const btn of $('tabs').children)btn.className=btn.value===key?'active':'';
  const hints={roof:r.roofText,site:r.plot+' · '+r.garden+' · Соседи — '+r.neighbours+' · Путь к площадке '+r.lot.path.toFixed(1)+' м',
   sheet:'Все стены выбранного дома',before:'Контрольный фасад без комнат с исходной крышей'};
  $('legend').textContent=hints[key]??'Синим показаны окна, оранжевым — наружные двери. Нажмите на план, чтобы увеличить.';
 }
 for(const [key,name] of tabs){
  const b=document.createElement('button');
  b.value=key;b.textContent=name;b.onclick=()=>choose(key);
  $('tabs').append(b);
 }
 choose('floor1');
}
function description(r){
 const {noRooms,original}=r.comparison;
 const change=o=>o.error?'отказ · '+o.error:o.conflicts.length+' из '+o.openings;
 return `<div class="notes"><div class="note"><h3>План и проёмы</h3>
 <p>${r.facade}</p><details><summary>Проверка перегородок</summary>
 <p>Проёмы за границами одной комнаты в исходном варианте — ${change(original)}. При отключении комнат с новой крышей — ${change(noRooms)}. В выбранном проекте — 0 из ${r.openings}. Контроль показывает работу ограничения.</p></details></div>
 <div class="note"><h3>Крыша и отделка</h3><p>${r.roofText} Основной по площади материал — ${r.material.toLowerCase()}.</p>
 <details><summary>Детали · применено ${r.applied.length}, пропущено ${r.skipped.length}</summary><p>${r.applied.map(k=>r.labels[k]).join(', ')}.</p><p>Пропущены — ${r.skipped.map(k=>r.labels[k]).join(', ')||'нет'}.</p></details></div></div>`;
}
function show(){
 const r=current=rows.find(v=>v.id===location.hash.slice(1))??rows[0];
 const path='houses/'+r.id+'/';
 $('home').value=r.id;
 $('open').href=r.href;
 $('focus').innerHTML=`<div class="hero"><div><a target="_blank" rel="noopener" href="${r.href}"><img alt="${r.label}" src="${r.image}"></a>
 <div class="info"><small>Профиль ${num(r.style)} / 24 · ${level(r)}</small><h1>${r.label}</h1>
 <p>${r.plan} · ${r.width} × ${r.depth} м · ${Math.round(r.area)} м² по контуру · ${r.windows} окон</p></div></div>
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
const notes=new Map(),storage='gf34.feedback';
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
  a.download='genfacade-34.json';
  a.href='data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify([...notes.values()],null,2));
  a.click();
 };
}
review();show();
