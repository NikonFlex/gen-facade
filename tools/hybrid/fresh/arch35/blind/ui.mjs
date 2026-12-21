import {schedule,valid,report} from './survey.mjs';

const $=id=>document.getElementById(id);
async function digest(bytes){
 const hash=await crypto.subtle.digest('SHA-256',bytes);
 return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,'0')).join('');
}
async function load(path){
 const response=await fetch('../'+path);
 if(!response.ok)throw Error('Файл недоступен');
 return response;
}
async function slide(q){
 const blob=await (await load(q.image)).blob();
 const photo=new Image();
 photo.src=URL.createObjectURL(blob);
 await photo.decode();
 q.imageHash=await digest(await blob.arrayBuffer());
 return photo.src;
}

function end(qs,picks,profiles){
 const result=report(qs,picks);
 $('test').hidden=true;
 $('finish').hidden=false;
 $('total').textContent='Совпадений с запросом — '+result.matches+' из 24';
 $('skips').textContent='Ответов «Не узнаю» — '+result.unknown+'.';
 $('total').focus();
 $('save').onclick=()=>{
  const link=document.createElement('a');
  link.download='genfacade-35-blind.json';
  const json=JSON.stringify({...result,profiles},null,2);
  link.href=URL.createObjectURL(new Blob([json],{type:'application/json'}));
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
 };
}

function options(q,profiles){
 const list=$('options'),next=$('next');
 list.replaceChildren();
 next.disabled=true;
 let choice;
 for(const n of [...q.options,null]){
  const button=document.createElement('button');
  button.textContent=n===null?'Не узнаю':profiles[n];
  button.setAttribute('aria-pressed','false');
  button.onclick=()=>{
   choice=n;
   for(const b of list.children)b.setAttribute('aria-pressed',String(b===button));
   next.disabled=false;
  };
  list.append(button);
 }
 return ()=>choice;
}

function run({qs,images,profiles,key}){
 let picks=[];
 const warn=()=>$('stored').textContent='Хранилище недоступно. Завершите проверку до закрытия страницы.';
 try{
  const saved=JSON.parse(localStorage.getItem(key));
  if(valid(qs,saved))picks=saved;
 }catch{warn()}
 function show(){
  const i=picks.length;
  if(i===qs.length)return end(qs,picks,profiles);
  $('test').hidden=false;
  $('photo').src=images[i];
  $('counter').textContent='Дом '+(i+1)+' из 24';
  document.querySelector('progress').value=i;
  const get=options(qs[i],profiles);
  $('next').textContent=i===23?'Показать результат →':'Дальше →';
  $('next').onclick=()=>{
   picks.push(get());
   try{localStorage.setItem(key,JSON.stringify(picks))}catch{warn()}
   window.scrollTo(0,0);
   show();
  };
 }
 show();
}

async function start(){
 const rows=await (await load('projects.json')).json();
 const profiles=Object.fromEntries(rows.map(r=>[r.style,r.label]));
 const qs=schedule(rows),images=await Promise.all(qs.map(slide));
 if(new Set(qs.map(q=>q.imageHash)).size!==24)throw Error('Повтор снимка');
 const key='gf35.blind.v1.'+await digest(new TextEncoder().encode(JSON.stringify({qs,profiles})));
 $('wait').hidden=true;
 run({qs,images,profiles,key});
}
start().catch(()=>{
 $('wait').hidden=false;
 $('wait').textContent='Не удалось загрузить проверку. Откройте страницу по HTTPS или через localhost и обновите её.';
});
