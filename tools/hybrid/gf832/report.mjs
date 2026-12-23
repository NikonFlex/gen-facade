import {root,panel,prior,menu,enrich,read,projectFor} from './run.mjs';
import {summarize} from './metrics.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {existsSync} from 'node:fs';

const {save,each}=await import('./base.mjs');
const {pickBest}=await import('../gf831/report.mjs');
const {render}=await import('../gf823/render.mjs');
const {collectDetails}=await import('../gf827/details.mjs');
const {side}=await import('../gf829/report.mjs');
const {findRoom}=await import('../gf5/geometry.mjs');

export function compare(first,seen,rows,order){
 const methods={};
 const start=seen.map(i=>first[i]);
 for(const [key,indices] of Object.entries(order)){
  const tried=start.slice();
  if(!tried.some(r=>r.ok)){
   for(const i of indices.slice(0,2)){
    tried.push(rows[i]);
    if(rows[i].ok)break;
   }
  }
  methods[key]={row:tried.find(r=>r.ok)??null,attempts:tried.length,tried};
 }
 methods.best={row:pickBest(first,rows)?.row??null,attempts:first.length+rows.length};
 return methods;
}

function issues(item,old,next,methods){
 const attempts=[...new Set(Object.values(methods).flatMap(m=>m.tried??[]).filter(r=>!r.ok))];
 const notes=[];
 if(!old.rows.length)notes.push('Первые пробы недоступны — '+side(old,undefined,[]).reason);
 if(!next.rows.length&&!methods.old.row)notes.push('Дополнительные варианты отсеяны — '+side(next,undefined,[]).reason);
 const doc={...old,rows:attempts};
 const details=collectDetails([item],()=>doc)[item.id];
 const scores=attempts.map(()=>({ok:null,decor:null}));
 for(const [i,r] of attempts.entries()){
  const names={old:'GF8.31',rule:'Правило',net:'Сеть',control:'Контрольная сеть'};
  const label=old.rows.includes(r)?'Первая пара':
   Object.keys(names).filter(k=>methods[k].tried.includes(r)).map(k=>names[k]).join(', ');
  notes.push(label+' — '+side(doc,i,scores,details[i]).reason);
 }
 if(item.id==='681-h32')notes.push('Резервный дом той же формы из серии 681050. В первой серии этот контур уже встречался в обучении.');
 return [...new Set(notes)];
}

function describe(project,row,baseA){
 if(!row)return {ok:false,extra:0,a:baseA,action:'Вариант не прошёл проверки',changes:[]};
 const cfg=row.repair?.local32;
 const changes=row.changes.map(([w,i],k)=>({
  wall:w+1,opening:i+1,shift:row.shifts?.[k]??0,sill:row.sills?.[k]??0,
  living:findRoom(project.input.rooms,project.input.level,w,project.input.fixed[w][i]).use==='living'
 }));
 assert.equal(changes.filter(x=>!x.living).length,row.extra);
 const action=[];
 if(cfg?.rail)action.push('Подгонка шага ограждения');
 if(cfg?.fold.length)action.push('Складывание ставней на выбранных окнах');
 if(cfg)action.push('Сохранены места установки');
 else if(row.repair)action.push('Согласование с декором');
 if(changes.some(x=>x.shift))action.push('Сдвиг осей');
 if(changes.some(x=>x.sill))action.push('Подъём подоконников');
 return {ok:true,extra:row.extra,a:row.a,action:action.join(' · ')||'Расширение на прежних осях',changes};
}

export function frame(item,old,next,order){
 const {id,project}=item;
 assert.equal(id,next.id);
 assert.equal(id,old.id);
 assert.equal(old.key,item.key);
 assert.equal(next.key,item.key);
 assert.deepEqual(old.base,next.base);
 const seq=prior(enrich(item,menu(item)).rows,old.rows);
 const methods=compare(old.rows,seq,next.rows,order);
 const baseA=old.base.a;
 const oldPossible=old.rows.concat(next.rows.slice(0,next.baseline)).some(r=>r.ok);
 const possible=Boolean(methods.best.row);
 const data={id,baseA,possible,oldPossible,issues:issues(item,old,next,methods),methods:{},walls:[]};
 const cache=new Map();
 for(const key of ['old','rule','net','best']){
  const {row}=methods[key],hash=row?.hash??old.base.hash;
  data.methods[key]=describe(project,row,baseA);
  if(!cache.has(hash))cache.set(hash,render(id,project,row?projectFor(project,row):project));
  for(const [i,w] of cache.get(hash).entries()){
   const wall=data.walls[i]??={wall:w.wall,source:w.old};
   assert.equal(wall.wall,w.wall);
   assert(wall.source===w.old);
   wall[key]=w.best;
  }
 }
 const all=old.rows.concat(next.rows);
 const reasons=[...new Set(all.filter(r=>!r.ok).map(r=>r.reason))];
 assert(all.every(r=>r.ok||r.reason?.trim()));
 const metrics={id,baseA,oldPossible,possible,reasons,methods,
  local:next.rows.length-next.baseline,localOK:next.rows.slice(next.baseline).filter(r=>r.ok).length};
 return {id,data,metrics};
}

export function results(frames){
 const docs=frames.map(f=>f.metrics);
 const stats=summarize(docs);
 return {...stats,withoutReserve:summarize(docs.filter(d=>d.id!=='681-h32')),
  baseA:docs.reduce((v,d)=>v+d.baseA,0)/docs.length,
  priorPossible:docs.filter(d=>d.oldPossible).length,
  gains:docs.filter(d=>!d.oldPossible&&d.possible).map(d=>d.id),
  local:docs.reduce((v,d)=>v+d.local,0),localOK:docs.reduce((v,d)=>v+d.localOK,0),
  unresolved:docs.filter(d=>!d.possible).map(({id,reasons})=>({id,reasons})),
  commonCosts:docs.map(({id,methods})=>({id,picks:Object.fromEntries(Object.entries(methods).map(([m,{row,attempts}])=>
   [m,{attempts,hash:row?.hash??null,extra:row?.extra,shifts:row?.shifts,sills:row?.sills,local:!!row?.repair?.local32}]))}))};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const step=process.argv[2];
 if(step==='frames'){
  const orders=read(root+'order.json'),control=read(root+'control/order.json');
  await each(step,item=>frame(item,read(root+'old/'+item.id+'.json'),read(root+'test/'+item.id+'.json'),
   {...orders[item.id],control:control[item.id]}));
 }else{
  assert.equal(step,'assemble');
  const frames=panel().map(({id})=>{
   const f=read(root+'frames/'+id+'.json');
   assert(f.id===id&&f.data.id===id&&f.metrics.id===id);
   return f;
  });
  assert(!existsSync(root+'results.json')&&!existsSync(root+'gallery.json'));
  save(root+'results.json',results(frames));
  save(root+'gallery.json',{cases:frames.map(f=>f.data)});
 }
}
