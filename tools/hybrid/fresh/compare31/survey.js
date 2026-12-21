const get=selector=>document.querySelector(selector);
const block=new URLSearchParams(location.search).get('block')??'1';
const labels={A:'А',tie:'Поровну',B:'Б'};
const sides=['A','B'];
const form=get('#pair form');
const answers=[];
const transitions={
 wait:['pair','failure','report'],
 pair:['wait'],
 failure:['wait'],
 report:[]
};
let panel='wait';
const errors={
 deck:'Не удалось загрузить блок. Проверьте ссылку и подключение.',
 image:'Не удалось открыть все фасады. Текущая пара сохранена.',
 key:'Не удалось получить ключ. Ваши ответы сохранены в этой вкладке.'
};

function show(target){
 if(!transitions[panel].includes(target))throw Error('Недоступный переход');
 get('#'+panel).hidden=true;
 panel=target;
 get('#'+panel).hidden=false;
}

async function attempt(code,operation){
 const controller=new AbortController();
 const timeout=setTimeout(()=>controller.abort(),30000);
 try{
  await operation(controller.signal);
 }catch{
  get('#reason').textContent=errors[code];
  get('#retry').onclick=()=>{
   show('wait');
   attempt(code,operation);
  };
  show('failure');
 }finally{
  clearTimeout(timeout);
 }
}

async function read(name,signal){
 if(!/^[1-4]$/.test(block))throw Error('Блок не найден');
 const response=await fetch(`${name}-${block}.json`,{signal,cache:'no-store'});
 if(!response.ok)throw Error('Данные недоступны');
 return response.json();
}

function shuffled(items){
 const copy=[...items];
 for(let i=copy.length-1;i>0;i--){
  const j=Math.floor(Math.random()*(i+1));
  [copy[i],copy[j]]=[copy[j],copy[i]];
 }
 return copy;
}

function question(name,field){
 for(const [value,title] of Object.entries(labels)){
  const label=document.createElement('label');
  const input=document.createElement('input');
  Object.assign(input,{name,type:'radio',value,required:true});
  label.append(input,title);
  field.append(label);
 }
}

function picture(src,title){
 const button=document.createElement('button');
 const img=new Image();
 img.alt=title;
 img.src=src;
 button.append(img);
 button.onclick=()=>{
  Object.assign(get('dialog img'),{src,alt:title});
  get('dialog').showModal();
 };
 return button;
}

function board(names,i){
 const section=document.createElement('div'),letter=labels[sides[i]];
 section.className='board';
 const title=document.createElement('b');
 title.textContent=letter;
 section.append(title,...names.map((src,j)=>picture(src,`Фасад ${letter} ${j+1}`)));
 return section;
}

function next(deck){
 const trial=deck[answers.length];
 if(!trial){
  get('#wait').textContent='Открываем результаты…';
  attempt('key',report);
  return;
 }
 const order=shuffled([0,1]);
 const images=order.map(i=>shuffled(trial.sides[i]));
 const step=answers.length+1;
 get('progress').value=answers.length;
 get('#block').textContent=`Блок ${block} · ${step} из ${deck.length}`;
 get('#pair h1').textContent=trial.label;
 get('#next').textContent=step===deck.length?'Завершить':'Дальше';
 get('#next').disabled=true;
 form.reset();
 form.onsubmit=event=>{
  event.preventDefault();
  if(panel!=='pair'||!form.checkValidity())return;
  answers.push({...trial,sides:images,order,...Object.fromEntries(new FormData(form))});
  show('wait');
  next(deck);
 };
 attempt('image',signal=>present(images,signal));
}

async function present(images,signal){
 get('#boards').replaceChildren(...images.map(board));
 const ready=[...document.querySelectorAll('#boards img')].map(img=>img.decode());
 const timeout=new Promise((_,reject)=>signal.addEventListener('abort',()=>reject(signal.reason)));
 await Promise.race([Promise.all(ready),timeout]);
 show('pair');
 get('#pair h1').focus({preventScroll:true});
 window.scrollTo(0,0);
}

function line(item){
 const tr=document.createElement('tr');
 for(const text of [item.label,...item.methods,labels[item.preference],labels[item.diversity]]){
  const td=document.createElement('td');
  td.textContent=text;
  tr.append(td);
 }
 return tr;
}

function summarize(results){
 const totals=field=>{
  const counts=Object.fromEntries(results[0].methods.map(name=>[name,0]));
  counts.tie=0;
  for(const answer of results){
   const vote=answer[field];
   counts[vote==='tie'?vote:answer.methods[sides.indexOf(vote)]]++;
  }
  return counts;
 };
 const signature=side=>side.toSorted().join('|');
 const same=results.filter(({sides:[a,b]})=>signature(a)===signature(b)).length;
 return {preference:totals('preference'),diversity:totals('diversity'),same};
}

function displaySummary({preference,diversity,same}){
 const format=counts=>Object.entries(counts)
  .map(([name,n])=>(name==='tie'?'ничьи':name)+' — '+n).join(' · ');
 const lines=['По предпочтению · '+format(preference),'По разнообразию · '+format(diversity),
  'Пар с одинаковым набором фасадов — '+same];
 get('#summary').replaceChildren(...lines.map(text=>Object.assign(document.createElement('p'),{textContent:text})));
}

async function report(signal){
 const key=await read('key',signal);
 const results=answers.map(a=>{
  const methods=a.order.map(i=>key[a.id][i]);
  if(!methods.every(Boolean))throw Error('Неизвестная пара');
  return {...a,methods};
 });
 const summary=summarize(results);
 displaySummary(summary);
 const study=get('main').dataset.study;
 const data=JSON.stringify({study,block,summary,answers:results},null,2);
 const link=get('#report a');
 link.download=study?`genfacade-${study}.json`:`genfacade-${block}.json`;
 link.href=URL.createObjectURL(new Blob([data],{type:'application/json'}));
 get('tbody').replaceChildren(...results.map(line));
 get('progress').value=results.length;
 show('report');
 window.scrollTo(0,0);
}

question('preference',form.querySelectorAll('fieldset')[0]);
question('diversity',form.querySelectorAll('fieldset')[1]);
form.onchange=()=>{get('#next').disabled=!form.checkValidity()};
attempt('deck',async signal=>{
 const data=await read('round',signal);
 if(!data.length)throw Error('Нет пар');
 get('progress').max=data.length;
 next(shuffled(data));
});
