import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {summary,audit} from './d36_votes.mjs';
import {homes} from './volumes.mjs';
import {labels} from './d36.mjs';
import {rowLabels} from './d36_rows.mjs';

const names={...labels,...rowLabels};
const factors={house:'Окна дома',row:'Один ряд',tone:'Палитра',frames:'Рамы'};
const views=['Объём','Обратный вид','Спереди','Справа','Сзади','Слева','Сверху','Прямой вид без деревьев'];
const roles={pro:'Архитектор',lay:'Без архитектурной практики',other:'Другое'};
const answers={a:'А',b:'Б',reject:'Оба не подходят',skip:'Пропуск',tie:'Равноценны'};
function page(r){
 const {home,white,views:[first]}=r;
 const images=[r.a,r.b].map(k=>({
  label:names[k],file:[home,k,Number(white),first].join('-')+'.webp',won:k===r.selection
 }));
 return {home:homes[home-1].name,factor:factors[r.factor],images,view:views[first],
  mode:white?'Нейтральный':'В цвете',answer:answers[r.code],seconds:Math.round(r.ms/1000)};
}
export function report(data){
 summary([data]);
 const rows=new Map();
 for(const r of data.responses)for(const k of [r.a,r.b]){
  const id=r.factor+'/'+k;
  if(!rows.has(id))rows.set(id,{factor:factors[r.factor],label:names[k],shown:0,decided:0,won:0});
  const v=rows.get(id);
  v.shown++;
  if(r.selection!==null)v.decided++;
  if(r.selection===k)v.won++;
 }
 const counts=[...rows.values()].sort((a,b)=>a.factor.localeCompare(b.factor,'ru')||b.won-a.won);
 return {role:roles[data.role],stats:audit(data),counts,pages:data.responses.map(page)};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)
 console.log(JSON.stringify(report(JSON.parse(readFileSync(process.argv[2],'utf8')))));
