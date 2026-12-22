import assert from 'node:assert/strict';
import {readFileSync,renameSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {catalog21} from '../fresh/synth/registry21.mjs';

const jobs={flowers:'Цветочницы',shutters:'Ставни · филёнчатые или дощатые',caps:'Сандрики'};
const methods={direct:'Прямая правка',rule:'Правило · 1 проба',net:'Сеть · 1 проба',
 net2:'Сеть · до 2 проб',rule2:'Правило · до 2 проб',oracle:'Перебор'};
const details=Object.fromEntries(catalog21.map(([id,,,label])=>[id,label]));
const score=n=>Number.isFinite(n)&&n>=0&&n<=100;
const count=n=>Number.isInteger(n)&&n>=0;

export function firstCase(cases){
 for(const method of ['net','net2']){
  const index=cases.findIndex(c=>c[method].s>c.direct.s&&c[method].image!==c.base.image);
  if(index>=0)return {index,method};
 }
 const choices=['net','net2','rule','rule2','oracle','direct'];
 const list=choices.flatMap(method=>cases.map((c,index)=>({
  index,method,gain:c[method].image===c.base.image?0:c[method].s-c.base.s
 })));
 const {index,method}=list.reduce((a,b)=>a.gain>=b.gain?a:b);
 return {index,method};
}

function checkDetail(record){
 assert(record.code===null||Object.hasOwn(details,record.code),'Нет названия детали');
 assert(record.scale===null||Number.isFinite(record.scale),'Не задан масштаб');
 assert.equal(typeof record.reason,'string');
}

function checkResult(result,images,total){
 checkDetail(result);
 assert(score(result.s)&&score(result.a)&&Number.isFinite(result.loss),'Не заданы оценки');
 assert(count(result.total)&&count(result.covered)&&result.covered<=result.total,'Неверный охват');
 assert.equal(result.total,total,'Изменилось количество окон');
 assert(Object.hasOwn(images,result.image)&&typeof images[result.image]==='string'&&
  images[result.image].length>0,'Не найден чертёж');
 assert(Array.isArray(result.attempts),'Нет истории проб');
 for(const attempt of result.attempts){
  checkDetail(attempt);
  assert.equal(typeof attempt.ok,'boolean');
 }
}

function validate({images,cases}){
 assert(Array.isArray(cases)&&cases.length,'Пустая подборка');
 const links=new Set();
 for(const c of cases){
  assert(typeof c.id==='string'&&c.id.length&&Object.hasOwn(jobs,c.job),'Неизвестная просьба');
  const key=encodeURIComponent(c.id)+'/'+c.job;
  assert(!links.has(key),'Повтор задания '+key);
  links.add(key);
  for(const name of ['base',...Object.keys(methods)])checkResult(c[name],images,c.base.total);
 }
}

export function build(data){
 validate(data);
 const template=readFileSync(new URL('./page.html',import.meta.url),'utf8');
 const payload={data,initial:firstCase(data.cases),methods,jobs,details};
 return template.replace('/*PAYLOAD*/',()=>JSON.stringify(payload).replaceAll('<','\\u003c'));
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const root='outputs/gf820/';
 const html=build(JSON.parse(readFileSync(root+'gallery.json','utf8')));
 const tmp=root+'index.'+process.pid+'.tmp';
 writeFileSync(tmp,html);
 renameSync(tmp,root+'index.html');
}
