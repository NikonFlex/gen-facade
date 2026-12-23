import {root,panel,projectFor} from './run.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');

const methods=['direct','rule','net'];
const sum=xs=>xs.reduce((a,b)=>a+b,0);
const mean=xs=>xs.length?sum(xs)/xs.length:null;
const possible=d=>d.rows.some(r=>r.ok);
const success=rows=>rows.find(r=>r.ok);

export function attempts(doc,order,budget){
 const out=[];
 for(const i of order.slice(0,budget)){
  out.push(doc.rows[i]);
  if(doc.rows[i].ok)break;
 }
 return out;
}

function compare(docs,orders,budget){
 const result={},ids={};
 for(const method of methods){
  const trials=docs.map(d=>attempts(d,orders[d.id][method],budget));
  const picks=trials.map(success),chosen=picks.filter(Boolean);
  ids[method]=new Set(docs.filter((_,i)=>picks[i]).map(d=>d.id));
  result[method]={
   success:chosen.length,s:mean(picks.map(r=>r?100:0)),
   a:mean(picks.map((r,i)=>r?.a??docs[i].base.a)),
   probes:sum(trials.map(t=>t.length)),
   extra:sum(chosen.map(r=>r.extra)),meanExtra:mean(chosen.map(r=>r.extra)),
   affected:chosen.filter(r=>r.extra>0).length,
   adapted:chosen.filter(r=>r.repair).length,
   folded:docs.filter((_,i)=>picks[i]?.repair?.fold).map(d=>d.id)
  };
 }
 const wins=[...ids.net].filter(id=>!ids.rule.has(id));
 const losses=[...ids.rule].filter(id=>!ids.net.has(id));
 return {...result,paired:{wins,losses,ties:docs.length-wins.length-losses.length}};
}

export function summarize(docs,orders){
 assert.deepEqual(docs.map(d=>d.id).sort(),Object.keys(orders).sort());
 const rejections={},screen={},missed=[];
 for(const d of docs){
  const indices=d.rows.map((_,i)=>i);
  for(const m of methods)assert.deepEqual([...orders[d.id][m]].sort((a,b)=>a-b),indices);
  for(const [k,n] of Object.entries(d.blocked))screen[k]=(screen[k]??0)+n;
  for(const r of d.rows){
   assert(Number.isInteger(r.extra)&&r.extra>=0);
   if(r.ok===true)assert(Number.isFinite(r.a)&&r.a>=d.base.a-1e-6&&r.a<=100);
   else{
    assert(r.ok===false&&r.reason?.trim());
    rejections[r.reason]=(rejections[r.reason]??0)+1;
   }
  }
  if(!possible(d))missed.push({id:d.id,blocked:d.blocked,reasons:[...new Set(d.rows.map(r=>r.reason))]});
 }
 const mixed=docs.filter(d=>possible(d)&&d.rows.some(r=>!r.ok));
 const both=ds=>({one:compare(ds,orders,1),two:compare(ds,orders,2)});
 return {houses:docs.length,baseA:mean(docs.map(d=>d.base.a)),possible:docs.filter(possible).length,
  empty:docs.filter(d=>!d.rows.length).length,variants:sum(docs.map(d=>d.rows.length)),
  accepted:sum(docs.map(d=>d.rows.filter(r=>r.ok).length)),...both(docs),
  mixed:{ids:mixed.map(d=>d.id),...both(mixed)},rejections,screen,missed};
}

function explain(reason){
 const ru={applied:'Потеря исходных деталей',outlets:'Меньше выпусков водостока',
  обзор:'Ухудшилась приватность',геометрия:'Нарушена геометрия',свет:'Снизилась освещённость'};
 return reason.split(/;\s*/).map(s=>ru[s]??s).join(', ');
}
function describe({repair:r,ok,extra,reason,a}){
 const label=r?[r.spacing&&'Шаг реек или торцов',r.boards&&'Сохранить число досок',r.fold&&'Складные ставни']
  .filter(Boolean).join(' и ')+' · стены '+r.walls.map(w=>w+1).join(', '):'Обычный монтаж';
 return {label,ok,extra,reason:explain(reason),a:ok?a:null};
}

function galleryCase(item,doc,order,render){
 const {id,project}=item;
 const net=attempts(doc,order.net,2),rule=attempts(doc,order.rule,2);
 const n=net[0]?.ok?net[0]:null,r=rule[0]?.ok?rule[0]:null;
 const draw=row=>render(id,project,row?projectFor(project,row):project);
 const first=draw(n||r),second=n&&r&&n.hash!==r.hash?draw(r):first;
 const walls=first.map(({wall,old,best},i)=>{
  assert.equal(old,second[i].old);
  return {wall,old,net:n?best:old,rule:r?second[i].best:old};
 });
 const issues=[];
 if(!doc.rows.length)issues.push('Все группы окон исключены до примерки. '+Object.keys(doc.blocked).map(explain).join(' · '));
 else if(!possible(doc))issues.push('В проверенном наборе все варианты отклонены. '+
  [...new Set(doc.rows.map(r=>explain(r.reason)))].join(' · '));
 else if(!success(net)||!success(rule))issues.push('В наборе есть допустимое решение за пределами попыток одного или обоих методов.');
 return {id,net:net.map(describe),rule:rule.map(describe),possible:possible(doc),issues,walls};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const {render}=await import('../gf823/render.mjs');
 const items=panel(false),orders=read(root+'order.json');
 assert.equal(items.length,48);
 const docs=items.map(({id,key})=>{
  const doc=read(root+'test/'+id+'.json');
  assert.equal(doc.id,id);
  assert.equal(doc.key,key);
  return doc;
 });
 save(root+'results.json',summarize(docs,orders));
 const cases=items.map((item,i)=>galleryCase(item,docs[i],orders[item.id],render));
 save(root+'gallery.json',{cases});
}
