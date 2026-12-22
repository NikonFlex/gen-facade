import assert from 'node:assert/strict';
import {readFileSync,renameSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const methods=['direct','net','rule','oracle'];
const jobs=['plaster','brick','wood'];
const score=value=>Number.isFinite(value)&&value>=0&&value<=100;
const label=value=>typeof value==='string'&&value.trim().length>0;

export function firstCase(cases){
 return cases.find(c=>c.net.s===100&&c.net.reduce&&c.direct.s<100)??cases[0];
}

function validateVariant(v,images,allowed){
 assert(score(v.s)&&score(v.a),'Оценка вне диапазона');
 assert(Number.isFinite(v.share)&&v.share>=0&&v.share<=1,'Неверная доля покрытия');
 assert(v.contrast===null||Number.isFinite(v.contrast)&&v.contrast>=0,'Неверный контраст');
 assert(typeof v.reduce==='boolean'&&(!v.reduce||allowed),'Нет разрешения сузить пояс');
 assert(label(v.theme)&&label(v.material)&&typeof v.reason==='string','Нет подписи варианта');
 assert(Object.hasOwn(images,v.image)&&label(images[v.image]),'Нет изображения варианта');
}

function validate({cases,images,stats,review}){
 const seen=new Set(),houses=new Set();
 assert(cases.length>0,'Пустая выборка');
 for(const c of cases){
  assert(label(c.id)&&label(c.text)&&jobs.includes(c.job)&&typeof c.allowed==='boolean','Неверная просьба');
  const key=JSON.stringify([c.id,c.job,c.allowed]);
  assert(!seen.has(key),'Повтор задания '+key);
  houses.add(c.id);
  seen.add(key);
  if(review)validateVariant(c.checked,images,c.allowed);
  for(const name of ['base',...methods])validateVariant(c[name],images,c.allowed);
 }
 assert.equal(seen.size,houses.size*jobs.length*2,'Неполная выборка');
 for(const method of methods){
  const {s,a,full}=stats[method];
  assert(score(s)&&score(a),'Нет сводной оценки');
  assert.equal(full,cases.filter(c=>c[method].s===100).length,'Неверная сводка '+method);
 }
}

export function build(data){
 validate(data);
 const template=readFileSync(new URL('./page.html',import.meta.url),'utf8');
 const index=data.cases.indexOf(firstCase(data.cases));
 const json=JSON.stringify(data).replaceAll('<','\\u003c');
 return template.replace('/*INITIAL*/',()=>String(index)).replace('/*DATA*/',()=>json);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const root='outputs/gf819/';
 const file=process.argv.includes('--review')?'reviewed.json':'gallery.json';
 const html=build(JSON.parse(readFileSync(root+file,'utf8')));
 const tmp=root+'index.'+process.pid+'.tmp';
 writeFileSync(tmp,html);
 renameSync(tmp,root+'index.html');
}
