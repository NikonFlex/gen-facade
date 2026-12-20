import {begin,record,compareCards,verifyCard,ensure,images} from './intake.mjs';
const $=id=>document.getElementById(id);
const questions=[
 ['Объём и силуэт','Как связаны корпус, выступы и крыша? Чем объясняются изломы силуэта?'],
 ['Ритм и оси','Какие проёмы собраны в группы? Где меняется повтор и чем это объясняется?'],
 ['Масштаб и равновесие','Сопоставьте окна и глухие части. Что уравновешивает крупную или смещённую группу?'],
 ['Вход и план','Как найти главный вход и что связывает окна с помещениями? Если подход неизвестен, отметьте это.'],
 ['Связь четырёх видов','Что продолжается за углом? Почему меняются проёмы, пояса и отделка?']
];
const ratings={accept:'Обоснованное решение',edit:'Требует изменения',unknown:'Неясно',na:'Неприменимо'};
const verdicts={keep:'Оставить',unclear:'Неясно',edit:'Переделать'};
const issues={known:'Знакомый проект',document:'Проверить исходные данные',coverage:'Комплект неполный',
 fast:'Просмотр короче секунды',confidence:'Низкая уверенность',change:'Изменение ответа после сверки',
 unclear:'Неясное решение',repair:'Предложена переделка',na:'Все группы неприменимы',
 no_architect:'Среди ролей нет архитектора',decision:'Разные итоговые решения'};
const coverage=['Планы всех уровней','Все четыре фасада','Разрез или 3D'];
let displayed,opinions,sheetURL;
let session,drawings=[],pins,active,started,zoom,busy=false;
function show(screen){
 for(const k of ['intro','observation','pause','done'])$(k).hidden=k!==screen;
 $('error').textContent='';
 window.scrollTo(0,0);
}
function reportIssue(e){$('error').textContent=e.message}
function select(name,title,options){
 return '<label>'+title+'<select name="'+name+'"><option value="">Выберите ответ</option>'+
 Object.entries(options).map(([v,t])=>'<option value="'+v+'">'+t+'</option>').join('')+'</select></label>';
}
const note=(k,title)=>'<label>'+title+'<textarea name="'+k+'"></textarea></label>';
function decision(blind){
 const info=blind?select('known','Знаком ли проект?',{no:'Нет',yes:'Да',maybe:'Не уверен'}):
 '<p>Что удалось проверить?</p>'+coverage.map(t=>'<label><input type="checkbox"> '+t+'</label>').join('')+
 select('defect','Качество документов',{clear:'Расхождений не заметил',conflict:'Есть расхождение',unknown:'Неясно'})+
 note('document','Листы и проверенные детали, сомнения');
 return '<h3>Весь дом</h3>'+info+select('decision','Как поступить с фасадами?',verdicts)+note('reason','Основание')+
 note('weak','Слабое место, даже если проект нравится')+note('repair','Минимальная правка при переделке')+
 select('confidence','Уверенность',{low:'Низкая',mid:'Средняя',high:'Высокая'});
}
function drawForm(){
 const blind=session.stage==='blind';
 $('pass').textContent=blind?'01　 /　 Впечатление по схеме':'02　 /　 Проверка по оригиналам';
 $('fields').innerHTML=questions.map(([title,text])=>'<section><h3>'+title+'</h3><p>'+text+'</p>'+
 select('rating','Оценка',ratings)+note('note','Укажите вид, фрагмент и основание')+'</section>').join('')+
 '<section>'+decision(blind)+'</section>';
 $('nav').replaceChildren(...[1,2,3,4,5,'Итог'].map((name,i)=>{
  const b=document.createElement('button');b.textContent=name;b.onclick=()=>stepTo(i);return b;
 }));
 $('page').replaceChildren(...drawings.map(({hash},i)=>new Option(
  (blind?'Схема':'Лист '+(i+1))+' · '+hash.slice(0,7),i)));
 pins=Array(5).fill(null);displayed=new Set();
 show('observation');stepTo(0);loadPage();
 started=performance.now();
}
function stepTo(i){
 active=i;
 $('error').textContent='';
 [...$('nav').children].forEach((el,k)=>el.classList.toggle('on',i===k));
 [...$('fields').children].forEach((el,k)=>el.hidden=i!==k);
 $('prev').disabled=i===0;
 $('next').textContent=i<5?'Дальше →':session.stage==='blind'?'Зафиксировать':'Завершить';
 const place=pins[i];
 if(place)$('page').value=String(drawings.findIndex(d=>d.hash===place.sheet));
 if(place)loadPage();
 mark();
}
function mark(){
 const pin=pins[active],visible=pin&&pin.sheet===drawings[Number($('page').value)].hash;
 $('tip').textContent=active===5?'Перечитайте вывод перед фиксацией.':pin?
  'Метка на листе '+(1+drawings.findIndex(d=>d.hash===pin.sheet)):'Коснитесь фрагмента. Для переделки метка обязательна.';
 $('clear').hidden=!pin;
 $('pin').hidden=!visible;
 if(visible)Object.assign($('pin').style,{left:pin.x*100+'%',top:pin.y*100+'%'});
}
function loadPage(){
 displayed.add($('page').value);
 $('error').textContent='';
 $('image').src=drawings[Number($('page').value)].url;
 zoom=100;$('paper').style.width='100%';
 $('canvas').scrollTo(0,0);mark();
}
function readForm(){
 const all=name=>[...$('fields').querySelectorAll('[name="'+name+'"]')].map(e=>e.value.trim());
 const values={ratings:all('rating'),notes:all('note'),pins,
  coverage:[...$('fields').querySelectorAll('input')].map(e=>e.checked)};
 for(const k of ['known','decision','reason','repair','weak','confidence','defect','document'])values[k]=all(k)[0];
 return values;
}
function advance(){
 try{
  const data=readForm();
  if(active<5&&data.ratings[active]&&data.notes[active]&&(data.ratings[active]!=='edit'||pins[active])){
   stepTo(active+1);return;
  }
  for(let i=0;i<5;i++){
   if(!data.ratings[i]||!data.notes[i]||(data.ratings[i]==='edit'&&!pins[i])){
    stepTo(i);throw Error('Нужны оценка и основание. При переделке поставьте метку на рисунке.');
   }
  }
  ensure(displayed.size===drawings.length,'Нужно открыть каждый загруженный лист. Переключатель над рисунком.');
  session=record(session,drawings.map(d=>d.hash),data,Math.round(performance.now()-started));
  drawings.forEach(d=>URL.revokeObjectURL(d.url));drawings=[];
  $('image').removeAttribute('src');$('fields').replaceChildren();
  if(session.stage==='done'){verifyCard(session);results([session])}
  else show('pause');
 }catch(e){reportIssue(e)}
}
function describe(answer,i){
 const n=answer.pins[i];
 const pin=n?' · '+n.sheet.slice(0,7)+' ('+Math.round(n.x*100)+'%, '+Math.round(n.y*100)+'%)':'';
 return ratings[answer.ratings[i]]+pin+'\n'+answer.notes[i];
}
function block(title,lines){
 const el=document.createElement('section'),h=document.createElement('h3');
 h.textContent=title;el.className='card';el.append(h);
 for(const line of lines){
  const p=document.createElement('p');p.textContent=line;el.append(p);
 }
 $('results').append(el);
}
function results(cards){
 const pair=cards.length===2?compareCards(...cards):null;
 opinions=cards;
 $('results').replaceChildren();
 $('heading').textContent=pair?'Сравнение двух карточек':'Оба просмотра завершены';
 const groups=items=>items.join(', ')||'нет';
 $('summary').textContent=pair?'Различия по группам до сверки — '+groups(pair.initial)+
  '. После сверки — '+groups(pair.differences)+'. '+pair.flags.map(k=>issues[k]).join(' · '):
  'Сохраните ответ перед выходом. Для сравнения нужен второй независимый просмотр.';
 $('save').hidden=!!pair;
 for(const [j,card] of cards.entries()){
  const [a,b]=card.answers;
  const title='Карточка '+(j+1)+' · '+verdicts[a.decision]+' → '+verdicts[b.decision];
  const missing=coverage.filter((_,k)=>!b.coverage[k]).join(', ')||'нет';
  block(title,['По схеме — '+a.reason+'\nСлабое место — '+a.weak+'\n'+a.repair,
   'По оригиналам — '+b.reason+'\nСлабое место — '+b.weak+'\n'+b.repair,
   'Документы — '+({clear:'расхождения не замечены',conflict:'есть расхождение',unknown:'неясно'})[b.defect],
   'Не проверено — '+missing+'\n'+b.document]);
 }
 questions.forEach(([title],i)=>block((i+1)+' · '+title,cards.map((card,j)=>{
  const [a,b]=card.answers;
  return 'Карточка '+(j+1)+'   /   Схема · '+describe(a,i)+'\nОригиналы · '+describe(b,i);
 })));
 show('done');
}
async function picture(file){
 const bytes=await file.arrayBuffer();
 const magic=Array.from(new Uint8Array(bytes,0,Math.min(4,bytes.byteLength))).join('.');
 ensure(magic==='137.80.78.71'||magic.startsWith('255.216.255.'),'Откройте PNG или JPEG');
 const url=URL.createObjectURL(new Blob([bytes],{type:magic.startsWith('137')?'image/png':'image/jpeg'}));
 try{
  const img=new Image();img.src=url;await img.decode();
  const sha=await crypto.subtle.digest('SHA-256',bytes);
  return {url,hash:Array.from(new Uint8Array(sha),v=>v.toString(16).padStart(2,'0')).join('')};
 }catch{URL.revokeObjectURL(url);throw Error('Рисунок не открылся. Нужен PNG или JPEG.')}
}
async function receive(input){
 if(busy||!input.files.length)return;
 busy=true;
 const items=[...input.files],pending=[];
 input.value='';
 try{
  if(input.id==='reviews'){
   ensure(items.length===2,'Выберите ровно две карточки');
   results(await Promise.all(items.map(async f=>JSON.parse(await f.text()))));return;
  }
  for(const file of items)pending.push(await picture(file));
  const keys=pending.map(d=>d.hash);
  images(keys);
  if(input.id==='neutral')session=begin(keys[0],$('role').value);
  else ensure(!keys.includes(session.key),'Не добавляйте схему первого просмотра к оригиналам');
  drawings=pending.sort((a,b)=>a.hash<b.hash?-1:1);
  drawForm();
 }catch(e){pending.forEach(d=>URL.revokeObjectURL(d.url));reportIssue(e)}
 finally{busy=false}
}
$('image').onclick=e=>{
 if(active===5)return;
 const box=e.currentTarget.getBoundingClientRect();
 const frac=(v,min,size)=>Math.max(0,Math.min(1,(v-min)/size));
 pins[active]={sheet:drawings[Number($('page').value)].hash,x:frac(e.clientX,box.left,box.width),
  y:frac(e.clientY,box.top,box.height)};
 mark();
};
for(const name of ['neutral','originals','reviews'])$(name).onchange=e=>receive(e.target);
$('open').onclick=()=>{
 if(!$('role').value){reportIssue(Error('Выберите роль'));return}
 $('neutral').click();
};
$('join').onclick=()=>$('reviews').click();
$('more').onclick=()=>$('originals').click();
$('prev').onclick=()=>stepTo(active-1);
$('next').onclick=advance;
$('page').onchange=loadPage;
$('clear').onclick=()=>{pins[active]=null;mark()};
for(const k of ['plus','minus'])$(k).onclick=()=>{
 zoom=Math.max(100,Math.min(500,zoom+(k==='plus'?50:-50)));
 $('paper').style.width=zoom+'%';
};
$('save').onclick=()=>{
 const link=document.createElement('a');
 link.download='review-'+session.id+'.json';
 const file=new Blob([JSON.stringify(session,null,2)],{type:'application/json'});
 link.href=URL.createObjectURL(file);
 link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
$('print').onclick=()=>window.print();
$('reset').onclick=()=>location.reload();
function overlayPins(hash){
 const found=[];
 $('dots').replaceChildren();
 for(const [j,card] of opinions.entries()){
  const answer=card.answers.find(a=>a.sheets.includes(hash));
  answer.pins.forEach((pin,i)=>{
   if(pin?.sheet!==hash)return;
   const dot=document.createElement('span');
   const label='Карточка '+(j+1)+' · '+questions[i][0]+' · '+answer.notes[i];
   dot.title=label;
   if(j===1)dot.className='second';
   Object.assign(dot.style,{left:pin.x*100+'%',top:pin.y*100+'%'});
   $('dots').append(dot);found.push(label);
  });
 }
 $('legend').textContent=found.length?'Точка — первая карточка. Кольцо — вторая.\n'+found.join('\n'):
  'На этом листе нет меток';
}
$('overlay').onclick=()=>$('overlayFile').click();
$('overlayFile').onchange=async e=>{
 const input=e.currentTarget||e.target;
 const [file]=input.files;
 input.value='';
 if(busy||!file)return;
 busy=true;
 $('evidence').hidden=true;
 $('error').textContent='';
 try{
  const sheet=await picture(file);
  if(!opinions[0].answers.some(a=>a.sheets.includes(sheet.hash))){
   URL.revokeObjectURL(sheet.url);throw Error('Это другой лист. Выберите тот же файл, что использовался при оценке.');
  }
  if(sheetURL)URL.revokeObjectURL(sheetURL);
  sheetURL=sheet.url;
  $('sourceSheet').src=sheet.url;
  overlayPins(sheet.hash);
  $('evidence').hidden=false;
 }catch(error){reportIssue(error)}
 finally{busy=false}
};
