import {start,submit,current,validate,dimensions} from './panel.mjs';
const $=id=>document.getElementById(id);
const groups=[
 ['Объём и силуэт','Как связаны основной объём и крыша? Чем объясняются изменения силуэта?'],
 ['Ритм и оси','Какие проёмы образуют группы? Где повтор меняется и почему?'],
 ['Масштаб и равновесие','Как соотносятся размеры проёмов, простенков и глухих частей?'],
 ['Вход и план','Что можно сказать о роли входов, подходе и связи проёмов с помещениями?'],
 ['Целостность четырёх видов','Что продолжается за углом? Где и почему меняется решение?']
];
const ratings={accept:'Обоснованное решение',edit:'Требует изменения',unknown:'Неясно',na:'Неприменимо'};
const key='gf783.review.v1',exposed=key+'.disclosed';
let deck,index,state,frame;
async function load(url){
 const r=await fetch(url,{cache:'no-store'});
 if(!r.ok)throw Error('Не удалось загрузить материалы. Обновите страницу.');
 return r.json();
}
function persist(next){
 const saved=JSON.parse(localStorage.getItem(key));
 if(saved&&(saved.id!==next.id||saved.answers.length>next.answers.length||
    JSON.stringify(next.answers.slice(0,saved.answers.length))!==JSON.stringify(saved.answers)))throw Error('Ответы изменились в другой вкладке. Обновите страницу.');
 if(localStorage.getItem(exposed)&&next.stage==='blind')next.disclosed=true;
 if(!validate(next,deck))throw Error('Эта версия карточки не подходит. Сохраните локальные ответы отдельно.');
 localStorage.setItem(key,JSON.stringify(next));
 state=next;
}
function formSelect(name,caption,entries){
 return '<label>'+caption+'<select name="'+name+'" required><option value="">Выберите ответ</option>'+
 Object.entries(entries).map(([v,t])=>'<option value="'+v+'">'+t+'</option>').join('')+'</select></label>';
}
function formGroup([name,text],i){
 const title=(i+1)+' · '+name;
 return '<fieldset><h3>'+title+'</h3><p>'+text+'</p>'+formSelect('ratings','Оценка',ratings)+
 '<label>Фрагмент и основание<textarea name="notes" placeholder="Вид, наблюдение и возможное объяснение" required></textarea></label></fieldset>';
}
function diagram(view,i){
 const {width:w,openings,crown,gable}=view;
 const e=crown[0][1],cx=w/2;
 const {width:b,height:h,baseline}=frame;
 const windows=openings.map(([x,width,y,height,door])=>
 '<rect x="'+(x-width/2)+'" y="'+y+'" width="'+width+'" height="'+height+'" fill="'+(door?'#775740':'#a7c7c7')+'" stroke="#2d4747" stroke-width=".054"/>').join('');
 const shape=crown.map(v=>v.join(',')).join(' ');
 return '<figure><figcaption>Вид '+(i+1)+'<small>'+w.toLocaleString('ru-RU')+' м</small></figcaption>'+
 '<svg role="img" aria-label="Вид '+(i+1)+'" viewBox="0 0 '+b+' '+h+'"><g transform="translate('+(b/2-cx)+' '+baseline+') scale(1 -1)">'+
 '<rect width="'+w+'" height="'+e+'" fill="#f3f1ea" stroke="#516867" stroke-width=".052"/>'+
 '<polygon points="'+shape+'" fill="'+(gable?'#f3f1ea':'#d0dcd9')+'" stroke="#516867" stroke-width=".052"/>'+
 windows+'<path d="M-.2 0H'+(w+.2)+'" stroke="#2d4747" stroke-width=".08"/></g></svg></figure>';
}
function sources(data){
 const part=document.createElement('div'),heading=document.createElement('b');
 heading.textContent=data.author+' · '+data.title;
 part.append(heading);
 const sub=document.createElement('p');
 sub.textContent=data.sheets+' Виды 1–4 по порядку — '+data.sides.join(', ')+'.';
 part.append(sub);
 for(const [text,href] of Object.entries(data.files)){
  const a=document.createElement('a');
  a.href=href;a.textContent=text+' ↗';a.target='_blank';a.rel='noopener noreferrer';
  part.append(a,document.createTextNode(' '));
 }
 return part;
}
function context(blind){
 if(blind)return formSelect('known','Вы ранее встречали этот проект?',{no:'Нет',yes:'Да',maybe:'Не уверен'});
 return formSelect('seen','Вы просмотрели исходные листы?',{yes:'Да',no:'Открыть или проверить не удалось'})+
 formSelect('defect','Каково качество исходных данных?',{clear:'Противоречий не заметил',conflict:'Есть расхождение',unknown:'Неясно'})+
 '<label>Листы, проверенные детали, сомнения<textarea name="document" required placeholder="Укажите лист или причину недоступности"></textarea></label>';
}
function finish(){
 const first=state.answers.slice(0,state.order.length);
 const changes=state.answers.slice(first.length).filter(r=>r.decision!==first.find(v=>v.key===r.key).decision);
 const repeat=first.find((r,i)=>first.findIndex(a=>a.key===r.key)!==i);
 const original=first.find(r=>r.key===repeat.key);
 const diff=original.ratings.filter((v,j)=>v!==repeat.ratings[j]).length;
 $('count').textContent='Первый просмотр — '+first.length+', сверка с листами — '+state.originals.length+
 '. Изменений общего решения относительно первой встречи — '+changes.length+
 '. В повторе общее решение '+(original.decision===repeat.decision?'совпало':'отличается')+
 '. Расхождений по пяти вопросам — '+diff+'.';
}
async function render(){
 $('error').textContent='';
 const done=state?.stage==='done';
 $('intro').hidden=!!state;$('done').hidden=!done;$('review').hidden=!state||done;
 $('reset').hidden=!state;
 window.scrollTo(0,0);
 if(!state)return;
 if(done){$('status').textContent='Оба просмотра завершены';finish();return}
 const blind=state.stage==='blind',id=current(state);
 $('status').textContent=blind?'Первый просмотр · '+(state.answers.length+1)+' из '+state.order.length:
 'Сверка с листами · '+(state.answers.length-state.order.length+1)+' из '+state.originals.length;
 $('title').textContent=blind?'Оценка по четырём видам':'Проверка по документации';
 $('views').innerHTML=deck.cards[id].views.map(diagram).join('');
 $('sheets').hidden=blind;
 $('guide').textContent=blind?'Оценивайте весь дом. Если на схемах чего-то не видно, поясните, чего не хватает.':'Откройте ссылки над видами. Заново оцените проект с учётом плана и оформления.';
 $('survey').reset();
 $('context').innerHTML=context(blind);
 $('groups').innerHTML=groups.map(formGroup).join('');
 if(!blind)$('survey').elements.seen.onchange=e=>{
  if(e.target.value!=='no')return;
  const fields=$('survey').elements;
  fields.defect.value='unknown';fields.decision.value='unclear';
  for(const field of fields.ratings)field.value='unknown';
 };
 if(!blind){
  localStorage.setItem(exposed,'yes');
  index??=await load('documents.json');
  if(!index[id])throw Error('Изменилась редакция исходных листов');
  $('sheets').replaceChildren(sources(index[id]));
 }
}
function fail(e){$('error').textContent=e.message}
$('start').onclick=()=>{
 try{
  const fresh=start(deck,$('role').value);
  fresh.disclosed=!!localStorage.getItem(exposed);
  persist(fresh);render().catch(fail);
 }catch(e){fail(e)}
};
$('survey').onsubmit=e=>{
 e.preventDefault();
 try{
  const data=new FormData(e.target);
  const fields={...Object.fromEntries(data),ratings:data.getAll('ratings'),notes:data.getAll('notes')};
  if(state.stage==='blind'&&localStorage.getItem(exposed))state.disclosed=true;
  persist(submit(state,fields));render().catch(fail);
 }catch(error){fail(error)}
};
$('credit').onclick=async()=>{
 try{
  if(!state||state.stage==='blind'){
   if(!confirm('Список раскроет авторов до завершения первого просмотра. Отметить это в карточке и открыть?'))return;
   localStorage.setItem(exposed,'yes');
   if(state)persist({...state,disclosed:true});
  }
  index??=await load('documents.json');
  $('authors').replaceChildren(...Object.values(index).map(sources));
  $('credits').showModal();
 }catch(e){fail(e)}
};
$('reset').onclick=()=>{
 if(!confirm('Удалить все ответы из этого браузера? Скачанный файл сохранится.'))return;
 localStorage.removeItem(key);location.reload();
};
$('download').onclick=()=>{
 const link=document.createElement('a');
 link.download='review-'+state.id+'.json';
 link.href=URL.createObjectURL(new Blob([JSON.stringify(state,null,2)],{type:'application/json'}));
 link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
try{
 deck=await load('screening.json');
 frame=dimensions(deck);
 $('total').textContent=Object.keys(deck.cards).length+1;
 state=JSON.parse(localStorage.getItem(key));
 if(state&&!validate(state,deck)){
  $('reset').hidden=false;$('start').disabled=true;
  throw Error('Сохранённые ответы относятся к другой редакции или повреждены.');
 }
 await render();
}catch(e){fail(e)}
