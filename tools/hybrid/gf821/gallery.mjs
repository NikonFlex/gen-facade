import assert from 'node:assert/strict';
import {readFileSync,renameSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const jobs={flowers:'Цветочницы',shutters:'Ставни',caps:'Сандрики'};
const titles={base:'Было',standard:'Обычный монтаж',repair:'С доработкой'};
const stages=Object.keys(titles);
const incorrect=w=>w.yes!==w.found;
const weak=w=>w.weak;
const inRange=(x,max)=>Number.isFinite(x)&&x>=0&&x<=max;

function verifyVariant(v,images){
 assert(Object.hasOwn(images,v.image)&&typeof images[v.image]==='string'&&images[v.image].length,
  'Не найдено изображение');
 assert(inRange(v.s,100)&&inRange(v.a,100)&&Number.isFinite(v.loss),'Неверные оценки');
 assert(typeof v.label==='string'&&typeof v.reason==='string','Нет описания');
 const ids=new Set();
 for(const x of v.windows){
  assert(Number.isInteger(x.opening)&&x.opening>=0&&!ids.has(x.opening),'Неверный номер проёма');
  assert(inRange(x.score,1),'Некорректная оценка сети');
  assert([x.yes,x.found,x.weak].every(value=>typeof value==='boolean'),'Неверный флаг окна');
  ids.add(x.opening);
 }
 return ids;
}

function verify({images,cases}){
 assert(Array.isArray(cases)&&cases.length,'Нет примеров');
 const seen=new Set();
 for(const c of cases){
  assert(typeof c.id==='string'&&c.id.length&&Object.hasOwn(jobs,c.job),'Неизвестный пример');
  const key=encodeURIComponent(c.id)+'/'+c.job;
  assert(!seen.has(key),'Повтор задания '+key);
  seen.add(key);
  const [base,...other]=stages.map(stage=>verifyVariant(c[stage],images));
  for(const ids of other)assert.deepEqual(ids,base,'Изменился набор окон');
 }
}

function totals(cases,key){
 const variants=cases.map(c=>c[key]);
 const windows=variants.flatMap(v=>v.windows);
 return {
  full:variants.filter(v=>v.s===100).length,
  avg:variants.reduce((sum,v)=>sum+v.s,0)/variants.length,
  total:windows.length,
  missed:windows.filter(w=>w.yes&&!w.found).length,
  extra:windows.filter(w=>w.found&&!w.yes).length,
  weak:windows.filter(weak).length
 };
}

export function prepare(data){
 verify(data);
 const {cases}=data;
 const rows=cases.map(c=>({
  gain:c.repair.s>c.standard.s,
  refusal:c.repair.s<100&&c.repair.s===c.base.s,
  error:stages.filter(k=>c[k].windows.some(incorrect)),
  weak:stages.filter(k=>c[k].windows.some(weak))
 }));
 const first=rows.findIndex(r=>r.gain);
 const fallback=cases.findIndex(c=>c.repair.s>c.base.s);
 const initial=first<0?Math.max(fallback,0):first;
 const stats=Object.fromEntries(stages.map(k=>[k,totals(cases,k)]));
 return {initial,rows,stats};
}

export function build(data){
 const panel={data,jobs,titles,...prepare(data)};
 const template=readFileSync(new URL('./page.html',import.meta.url),'utf8');
 return template.replace('/*PAYLOAD*/',()=>JSON.stringify(panel).replaceAll('<','\\u003c'));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const dir='outputs/gf821/';
 const data=JSON.parse(readFileSync(dir+'gallery.json','utf8'));
 const {test}=JSON.parse(readFileSync(dir+'change.json','utf8'));
 data.deltas={};
 for(const {image,opening,net} of test.pairs){
  assert(Object.hasOwn(data.images,image));
  const table=data.deltas[image]??={};
  assert(!Object.hasOwn(table,opening)&&net.length===2);
  table[opening]=net;
 }
 const html=build(data);
 const tmp=dir+'index.'+process.pid+'.tmp';
 writeFileSync(tmp,html);
 renameSync(tmp,dir+'index.html');
}
