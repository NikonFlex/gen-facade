import {PROTOCOL,answer,begin,order,validate} from './assignment.mjs?v=2';
import {sheet,front,plans} from './pair_views.mjs';

const $=id=>document.getElementById(id);
const task=new URLSearchParams(location.search).get('task')==='entry'?'entry':'pairs';
const entry=task==='entry',key=PROTOCOL+'-'+task;
const exposure=kind=>'gf783-seen-'+kind;
const read=()=>JSON.parse(localStorage.getItem(key));
const error=e=>{$('alert').textContent=e.message};
let state,files,deck,started,ready=false;
const data=new Map();
async function load(path,expected){
 const response=await fetch(path,{cache:'no-store'});
 if(!response.ok)throw Error('Не удалось открыть '+path);
 const bytes=await response.arrayBuffer();
 const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
 if([...digest].map(v=>v.toString(16).padStart(2,'0')).join('')!==expected)throw Error('Другая версия задания');
 return JSON.parse(new TextDecoder().decode(bytes));
}
function persist(next){
 const previous=read();
 if(JSON.stringify(previous)!==JSON.stringify(state??null))throw Error('Ответы изменились в другой вкладке. Обновите страницу.');
 if(!validate(next,files.version))throw Error('Неверные ответы или версия задания');
 localStorage.setItem(key,JSON.stringify(next));state=next;
}
function options(name,items){
 return '<div class="options">'+Object.entries(items).map(([v,t])=>
  `<label><input required type="radio" name="${name}" value="${v}">${t}</label>`).join('')+'</div>';
}
function showPair(trial){
 const c=deck.cases[trial.index],colors=deck.palettes[trial.color];
 $('plans').innerHTML=plans(c,deck.thickness);
 $('size').textContent=c.size.slice(0,2).map(mm=>(mm/1000).toLocaleString('ru-RU')).join(' × ')+' м';
 $('description').textContent=c.mode==='blind'?'Вход задан. Окна можно расставить.':'Все проёмы заданы. Голубым отмечены окна.';
 $('sheets').innerHTML=['left','right'].map((side,i)=>`<section class="sheet">
  <small>${i?'Справа':'Слева'}</small><div>${sheet(c,trial[side],colors)}</div>
  <p class="light">Можно ли оставить этот вариант без обязательной переделки?</p>
  ${options(side,{yes:'Да',no:'Нет'})}</section>`).join('');
 $('preference').innerHTML=options('pick',{left:'Левый',tie:'Равноценны',right:'Правый'});
 $('pair').hidden=false;
}
function advance(){
 ready=false;$('alert').textContent='';
 const trials=order(state),n=state.answers.length;
 $('progress').textContent=String(Math.min(n+1,trials.length))+' / '+trials.length;
 if(n===trials.length){
  $('pair').hidden=$('entry').hidden=true;$('finish').hidden=false;
  $('summary').textContent='Ответы сохранены локально. Пропущено заданий — '+state.answers.filter(a=>a.pick==='skip').length+'.';
  return;
 }
 if(entry){
  const c=data.get(trials[n].index);
  $('front').innerHTML=front(c.front,c.colors);$('entry').hidden=false;
 }else showPair(trials[n]);
 scrollTo(0,0);
 requestAnimationFrame(()=>requestAnimationFrame(()=>{started=performance.now();ready=true}));
}
async function start(){
 try{
  $('begin').disabled=true;
  const slot=Number($('slot').value),id=(slot===-1?'demo-':'local-')+crypto.randomUUID();
  const prior=Boolean(localStorage.getItem(exposure(entry?'pairs':'entry')));
  const next=state??begin(Math.max(slot,0),files.version,id,task,prior);

  if(entry){
   for(const t of order(next)){
    const path='entry-'+t.index+'-'+Number(t.show)+'.json';
    data.set(t.index,await load(path,files.files[path]));
   }
  }else deck=await load('pairs.json',files.version);
  persist({...next,prior:next.prior||prior});
  localStorage.setItem(exposure(task),'yes');
  $('intro').hidden=true;advance();
 }catch(e){error(e);$('begin').disabled=false}
}
function record(v){
 if(!ready)return;
 try{
  const prior=state.prior||Boolean(localStorage.getItem(exposure(entry?'pairs':'entry')));
  persist(answer({...state,prior},v,Math.round(performance.now()-started)));
  advance();
 }catch(e){error(e)}
}
function init(){
 state=read();
 if(state&&(state.task!==task||!validate(state,files.version)))throw Error('Сохранённый сеанс несовместим с этой серией.');
 $('slot').add(new Option('Демо',-1));
 for(let i=0;i<12;i++)$('slot').add(new Option('Место '+(i+1),i));
 if(state){
  $('slot').value=state.id.startsWith('demo-')?-1:state.slot;
  $('slot').disabled=true;$('begin').textContent=state.answers.length===order(state).length?'К результату':'Продолжить';
 }
 $('title').textContent=entry?'Где главный вход?':'Какие фасады вы бы выбрали?';
 $('guide').textContent=entry?'Четыре дома, вид со стороны подхода. Укажите главный вход по первому впечатлению. Время измеряется с появления рисунка. Для независимой пробы нужны люди, не видевшие пар.':
  'Десять показов. Оцените каждый вариант отдельно, затем сравните их. Оба могут быть удачными или требовать переделки. Если сведений недостаточно, пропустите пару.';
 $('other').href=entry?'pairs.html':'pairs.html?task=entry';
 $('other').textContent=entry?'Сравнение пар ↗':'Отдельная проба входа ↗';
 $('begin').disabled=false;
}
$('begin').onclick=start;
$('pair').onsubmit=e=>{
 e.preventDefault();
 const f=new FormData(e.target);
 record({pick:f.get('pick'),left:f.get('left')==='yes',right:f.get('right')==='yes'});
};
$('zoom').onclick=()=>{
 $('zoom').textContent=$('pair').classList.toggle('large')?'Свернуть виды':'Увеличить виды';
};
$('skip').onclick=()=>record({pick:'skip',left:null,right:null});
for(const button of $('entry').querySelectorAll('button')){
 button.onclick=()=>record({pick:button.value==='skip'?'skip':Number(button.value)});
}
$('save').onclick=()=>{
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob([JSON.stringify(state)],{type:'application/json'}));
 link.download=task+'-'+state.id+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
$('restart').onclick=()=>{
 if(JSON.stringify(read())!==JSON.stringify(state))return error(Error('Сеанс уже изменился.'));
 if(!confirm('Стереть завершённый сеанс из этого браузера?'))return;
 localStorage.removeItem(key);location.reload();
};
try{
 files=await load('pair-files.json','a14cdbf27ee53ad97c77914cb61373b5d16998e71d0445b9c302dff09a562b2c');
 init();
}catch(e){error(e)}
