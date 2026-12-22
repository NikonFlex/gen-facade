import assert from 'node:assert/strict';
import {readFileSync,renameSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const stages={base:'Исходный дом',first:'Первая попытка',best:'Совместный поиск'};
const names={same:'Нет новой детали',flowers:'Цветочницы',shutters:'Ставни',caps:'Сандрики'};
const expected=['shutters','same'];
const correct=pair=>expected.every((label,i)=>pair[i]===label);
const samples=c=>c.vision??[];

function verifyVariant(v){
 assert(typeof v.image==='string'&&v.image.length,'Нет чертежа');
 assert(typeof v.label==='string','Нет подписи');
 for(const key of ['s','a','width','shutters','finish'])
  assert(Number.isFinite(v[key])&&v[key]>=0&&v[key]<=100,'Некорректная оценка '+key);
 assert(Number.isFinite(v.loss),'Некорректная потеря света');
}

function verify({cases}){
 assert(Array.isArray(cases)&&cases.length,'Нет домов');
 const ids=new Set();
 for(const c of cases){
  assert(typeof c.id==='string'&&c.id.length&&!ids.has(c.id),'Неизвестный или повторный дом');
  ids.add(c.id);
  for(const key of Object.keys(stages))verifyVariant(c[key]);
  assert(Array.isArray(c.issues)&&c.issues.every(x=>typeof x==='string'),'Неверный список причин');
  const openings=new Set();
  for(const w of samples(c)){
   assert(Number.isInteger(w.opening)&&w.opening>=0&&!openings.has(w.opening),'Неверный номер проёма');
   openings.add(w.opening);
   for(const p of [w.direct,w.isolated])
    assert(Array.isArray(p)&&p.length===2&&p.every(x=>Object.hasOwn(names,x)),'Неверная пара ответов');
  }
 }
}

function totals(cases,key){
 const mean=metric=>cases.reduce((sum,c)=>sum+c[key][metric],0)/cases.length;
 return {full:cases.filter(c=>c[key].s===100).length,s:mean('s'),a:mean('a')};
}

export function prepare(data){
 verify(data);
 const {cases}=data;
 const all=cases.map((_,i)=>i);
 const gain=all.filter(i=>cases[i].best.s>cases[i].first.s);
 const partial=all.filter(i=>cases[i].best.s<100);
 const errors=all.filter(i=>samples(cases[i]).some(w=>!correct(w.direct)||!correct(w.isolated)));
 const initial=gain.find(i=>cases[i].best.s===100)??gain[0]??0;
 const summary=Object.fromEntries(Object.keys(stages).map(k=>[k,totals(cases,k)]));
 const windows=cases.flatMap(samples);
 const count=key=>windows.filter(w=>correct(w[key])).length;
 const checks={total:windows.length,direct:count('direct'),isolated:count('isolated')};
 return {initial,summary,filters:{all,gain,partial,errors},checks};
}

export function build(data){
 const panel={cases:data.cases,stages,names,expected,...prepare(data)};
 const page=readFileSync(new URL('./page.html',import.meta.url),'utf8');
 return page.replace('/*PAYLOAD*/',()=>JSON.stringify(panel).replaceAll('<','\\u003c'));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const root='outputs/gf822/';
 const tmp=root+'index.'+process.pid+'.tmp';
 writeFileSync(tmp,build(JSON.parse(readFileSync(root+'gallery.json','utf8'))));
 renameSync(tmp,root+'index.html');
}
