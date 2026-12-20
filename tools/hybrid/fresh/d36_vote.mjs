import {schedule,result} from './d36_pairs.mjs';

const $=id=>document.getElementById(id);
const seed=crypto.getRandomValues(new Uint32Array(1))[0],items=schedule(seed);
const names=['Объём','Обратный вид','Спереди','Справа','Сзади','Слева','Сверху','Без деревьев'];
const choices={a:'Выбираю А',b:'Выбираю Б',tie:'Равноценны',reject:'Оба не подходят',skip:'Пропустить'};
const answers=[],seen=items.map(()=>new Set());
let index=0,role,serial=0,started;
const elapsed=items.map(()=>0);
function src(p,k,i){
 const name=[p.home,k,Number(p.white),i].join('-');
 return window.photos?.[name]||'views/'+name+'.webp';
}
function lock(value){
 for(const b of $('actions').children)b.disabled=value;
}
async function view(i){
 const p=items[index],version=++serial;
 const pictures=[$('left'),$('right')];
 stopTiming();
 lock(true);
 $('note').textContent='Загрузка…';
 [...$('angles').children].forEach(b=>b.setAttribute('aria-pressed',Number(b.value)===i));
 pictures.forEach((img,j)=>{img.style.visibility='hidden';img.src=src(p,j?p.b:p.a,i)});
 try{await Promise.all(pictures.map(img=>img.decode()))}
 catch{if(version===serial)$('note').textContent='Не удалось открыть вид. Выберите другую сторону.';return}
 if(version!==serial)return;
 pictures.forEach(img=>img.style.visibility='visible');
 seen[index].add(i);
 started=performance.now();
 lock(false);
 $('note').textContent='';
}
function stopTiming(){
 if(started!==undefined&&index<items.length)elapsed[index]+=performance.now()-started;
 started=undefined;
}
function page(){
 $('intro').hidden=true;
 $('quiz').hidden=index===items.length;
 $('finish').hidden=index!==items.length;
 if(index===items.length)return;
 $('counter').textContent='ПАРА　'+(index+1)+' / '+items.length;
 $('fill').style.width=100*index/items.length+'%';
 $('back').disabled=!index;
 const p=items[index];
 const first=p.factor==='row'?7:window.defaults[[p.home,p.a,p.b,Number(p.white)].join('-')]??0;
 const order=[first,...[0,1,2,3,4,5].filter(n=>n!==first)];
 $('angles').replaceChildren(...order.map(i=>{
  const b=document.createElement('button');
  b.value=i;b.textContent=names[i];b.onclick=()=>view(i);return b;
 }));
 $('actions').replaceChildren(...Object.entries(choices).map(([code,text])=>{
  const b=document.createElement('button');
  b.textContent=text;
  b.setAttribute('aria-pressed',answers[index]===code);
  b.onclick=()=>{stopTiming();answers[index++]=code;page()};
  return b;
 }));
 view(first);
}
function download(){
 const data={study:'D36-v1',role,seed,responses:items.map((p,i)=>({
  ...p,code:answers[i],selection:result(p,answers[i]),views:[...seen[i]],ms:Math.round(elapsed[i])
 }))};
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
 a.download='D36-'+seed+'.json';
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
for(const id of ['pro','lay','other'])$(id).onclick=()=>{role=id;page()};
$('save').onclick=download;
$('back').onclick=$('edit').onclick=()=>{stopTiming();index--;page()};
