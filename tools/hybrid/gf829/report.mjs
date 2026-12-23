import {root,panel,projectFor,read,save} from './data.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {describe} from '../gf827/gallery.mjs';
import {DECOR_REASON,summarize} from './metrics.mjs';

const {collectDetails}=await import('../gf827/details.mjs');
const {render}=await import('../gf823/render.mjs');

// At fixed minimum extra, only a mixture of successes and refusals distinguishes rankings.
export function diagnostics(docs,orders){
 const mixed=[],costBarrier=[];
 let rule=0,net=0;
 for(const {id,rows} of docs){
  if(!rows.some(r=>r.ok))continue;
  const min=Math.min(...rows.map(r=>r.extra));
  const cheapest=rows.filter(r=>r.extra===min);
  if(!cheapest.some(r=>r.ok)){costBarrier.push(id);continue;}
  if(cheapest.every(r=>r.ok))continue;
  mixed.push(id);
  rule+=Number(rows[orders[id].rule[0]].ok);
  net+=Number(rows[orders[id].net[0]].ok);
 }
 return {mixed,costBarrier,rule,net};
}

function reason(row,detail){
 if(row.ok)return '';
 if(row.reason===DECOR_REASON){
  const messages=[];
  for(const [kind,label] of [['lost','Исчезли'],['added','Добавились']]){
   const names=detail[kind].map(p=>p.label+' (стена '+p.wall+(p.opening?', проём '+p.opening:'')+')');
   if(names.length)messages.push(label+' '+names.join(', '));
  }
  if(messages.length)return messages.join('. ');
 }
 const cause=row.reason.replaceAll(';',',').replaceAll('обзор','ухудшилась приватность')
  .replaceAll('applied','потеряны детали').replaceAll('outlets','меньше выпусков водостока');
 return detail.geometry?.length?cause+' ('+detail.geometry.join(', ')+')':cause;
}

export function side(doc,index,scores,detail={}){
 if(index===undefined){
  const rules=[...new Set(Object.keys(doc.blocked).flatMap(x=>x.split('; ')))];
  return {index:-1,ok:false,a:doc.base.a,extra:0,prob:null,decor:null,action:'Нет допустимой группы окон',
   reason:rules.join(', ')||'Сохранён исходник'};
 }
 const row=doc.rows[index];
 const repair=describe(row.repair)+(row.repair?.sites?' · прежние места деталей':'');
 const walls=[...new Set(row.changes.map(([w])=>w+1))];
 return {index,ok:row.ok,a:row.ok?row.a:doc.base.a,extra:row.ok?row.extra:0,
  prob:scores[index].ok,decor:scores[index].decor,
  action:'Вариант '+(index+1)+' · стены '+walls.join(', ')+' · '+repair,reason:reason(row,detail)};
}

export function compare(item,doc,order,scores){
 const {id,project}=item;
 const indices=[...new Set([order.net[0],order.rule[0]].filter(Number.isInteger))];
 const details=collectDetails([item],()=>({...doc,rows:indices.map(i=>doc.rows[i])}))[id];
 const first=method=>{
  const i=order[method][0];
  return side(doc,i,scores,details[indices.indexOf(i)]);
 };
 const rule=first('rule'),net=first('net');
 const seen=new Map();
 function images(pick){
  const idx=pick.ok?pick.index:-1;
  if(!seen.has(idx)){
   const next=idx<0?project:projectFor(project,doc.rows[idx]);
   seen.set(idx,render(id,project,next));
  }
  return seen.get(idx);
 }
 const a=images(rule),b=images(net);
 const walls=a.map(({wall,old,best},i)=>{
  assert(b[i].old===old&&b[i].wall===wall);
  return {wall,old,rule:best,net:b[i].best};
 });
 return {id,possible:doc.rows.some(r=>r.ok),baseA:doc.base.a,rule,net,walls};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const items=panel(),orders=read(root+'order.json'),scores=read(root+'scores.json');
 const docs=items.map(({id})=>read(root+'test/'+id+'.json'));
 const train=read(root+'fit.json').train_ids.map(id=>read(root+'train/'+id+'.json'));
 const results=summarize(docs,orders,scores,train);
 results.selection=diagnostics(docs,orders);
 save(root+'results.json',results);
 const cases=items.map((item,i)=>compare(item,docs[i],orders[item.id],scores[item.id]));
 save(root+'gallery.json',{cases});
}
