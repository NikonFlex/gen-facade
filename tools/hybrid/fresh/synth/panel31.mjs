import {elevation21,generate} from './core.mjs';
import {profiles21} from './styles21.mjs';
import {search31} from './search31.mjs';
import {exhibit31,protocol31} from './rank31.mjs';

const get=id=>document.getElementById(id+'31');
const text=(tag,content)=>Object.assign(document.createElement(tag),{textContent:content});
const percent=n=>Math.round(n*100)+'%';

function choice(lib,row,open){
 const {input}=row.project,h=generate(lib,input);
 const button=document.createElement('button');
 const image=document.createElement('img');
 image.alt='Входной фасад';
 image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(elevation21(h,h.walls[0]));
 button.append(image,text('b',lib.plans[input.plan].name+' · '+lib.roofs[input.roof]));
 button.append(text('span',input.width+' × '+input.depth+' м · '+input.floors+' эт. · '+row.openings+' проёмов'));
 button.append(text('span','Детали профиля '+percent(row.rules)+' · Баланс '+percent(row.balance)));
 button.append(text('span','Выпуски стока · '+row.outlets+'  /  Пропущено деталей · '+row.skipped.length));
 button.append(text('span','Совпадения · '+(row.hits.join(', ')||'нет')+' / Оценка '+percent(row.score)));
 button.append(text('b','Открыть в студии ↗'));
 button.onclick=()=>{
  get('pick').close();
  open(row.project);
  document.getElementById('stage').scrollIntoView();
 };
 return button;
}

function display(lib,result,open){
 const method=get('method').value;
 const {rows,missing}=method==='showcase'?exhibit31(result.pool):result.methods[method];
 get('status').textContent='Допущено '+result.pool.length+' из '+(result.pool.length+result.rejected.length)+
  '. Выбрано '+rows.length+'. '+(missing?'Не хватает разных объёмов · '+missing:'');
 get('choices').replaceChildren(...rows.map(row=>choice(lib,row,open)));
 const reasons=new Map();
 for(const {reason} of result.rejected)reasons.set(reason,(reasons.get(reason)??0)+1);
 const lines=[...reasons].map(([reason,n])=>text('p',n+' × '+reason));
 get('why').replaceChildren(...lines);
 get('why').parentElement.hidden=!lines.length;
}

async function run(lib,base,open){
 const request={mode:get('mode').value,style:+get('style').value,seed:get('seed').valueAsNumber};
 get('choices').replaceChildren();
 get('why').parentElement.hidden=true;
 get('method').disabled=true;
 get('method').onchange=null;
 get('pick').showModal();
 try{
  const result=await search31(lib,base,request,async(n,total)=>{
   get('status').textContent='Проверяем проекты · '+n+' из '+total;
   await new Promise(resolve=>setTimeout(resolve,0));
   if(!get('pick').open)throw Error('Подбор отменён');
  });
  get('method').disabled=false;
  get('method').onchange=()=>display(lib,result,open);
  display(lib,result,open);
 }catch(e){get('status').textContent=e.message}
}

export function panel31(lib,snapshot,open){
 for(const {id,label} of profiles21)get('style').add(new Option(label,id));
 get('seed').value=protocol31.seed;
 get('find').onclick=async()=>{
  get('find').disabled=true;
  try{await run(lib,snapshot(),open)}
  finally{get('find').disabled=false}
 };
 let source;
 return house=>{
  const card=lib.houses.find(c=>c.id===house);
  if(card&&source!==house)get('style').value=card.style;
  source=house;
  if(get('pick').open)get('pick').close();
 };
}
