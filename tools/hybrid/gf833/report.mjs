import {root,panel,each,read,save,projectFor,menu} from './data.mjs';
import {compare} from '../gf832/report.mjs';
import {summarize,reliability} from './metrics.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {render}=await import('../gf823/render.mjs');
const {collectDetails}=await import('../gf827/details.mjs');
const {side}=await import('../gf829/report.mjs');
const {findRoom}=await import('../gf5/geometry.mjs');

export function choices(first,rows,order){
 const start=first.indices.map(i=>first.rows[i]);
 const methods=compare(start,start.map((_,i)=>i),rows,order);
 for(const m of Object.values(methods))m.second=(m.tried??[]).slice(start.length);
 return methods;
}

export function explain(history){
 if(!history.length)return 'Общих проб не было. Группы окон не прошли предварительные проверки.';
 const notes=new Set();
 for(const {reason,detail} of history){
  for(const [key,label] of [['lost','Исчезли'],['added','Добавились']]){
   for(const p of detail[key]??[]){
    const place='стена '+p.wall+(p.opening==null?'':', окно '+p.opening);
    notes.add(label+' — '+p.label+' ('+place+')');
   }
  }
  if(detail.geometry?.length)notes.add(detail.geometry.join(', '));
  if(reason.includes('обзор'))notes.add('Приватность со стороны улицы, стена 1');
 }
 return [...notes].join('. ')||'Точная привязка отказа к детали отсутствует.';
}

export function preliminary(clean,base){return side({...clean,base},undefined,[]).reason;}

function diagnostics(item,first,doc,methods){
 const start=first.indices.map(i=>first.rows[i]);
 const tried=[...new Set(Object.values(methods).flatMap(m=>m.tried??[]).filter(r=>!r.ok))];
 const context={...doc,rows:tried};
 const details=collectDetails([item],()=>context)[item.id];
 const history=[],notes=new Set();
 if(!start.length)notes.add('Предварительная проверка — '+preliminary(menu(item),first.base));
 if(!doc.rows.length&&!methods.best.row)notes.add('Дополнительные пробы — '+side(doc,undefined,[]).reason);
 const labels={old:'GF8.32',rule:'Правило',control:'Контроль',net:'Сеть с привязкой'};
 const scores=tried.map(()=>({ok:null,decor:null}));
 for(const [i,r] of tried.entries()){
  const names=Object.keys(labels).filter(k=>methods[k].second.includes(r)).map(k=>labels[k]);
  const detail=details[i],reason=r.reason;
  if(start.includes(r))history.push({reason,detail});
  notes.add((start.includes(r)?'Общая проба':names.join(', '))+' — '+side(context,i,scores,detail).reason);
 }
 const focus=start.some(r=>r.ok)?'Расширение прошло на общем этапе. Повторный выбор не требовался.':explain(history);
 return {focus,issues:[...notes]};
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

export function frame(item,first,doc,order){
 const {id,project}=item;
 assert.equal(id,first.id);
 assert.equal(id,doc.id);
 assert.equal(doc.key,item.key);
 assert.deepEqual(first.base,doc.base);
 const methods=choices(first,doc.rows,order);
 const baseA=first.base.a;
 const data={id,baseA,possible:!!methods.best.row,oldPossible:!!methods.old.row,
  ...diagnostics(item,first,doc,methods),methods:{},walls:[]};
 const cache=new Map();
 for(const [key,{row}] of Object.entries(methods)){
  const hash=row?.hash??first.base.hash;
  data.methods[key]=describe(project,row,baseA);
  if(!cache.has(hash))cache.set(hash,render(id,project,row?projectFor(project,row):project));
  for(const [i,w] of cache.get(hash).entries()){
   const wall=data.walls[i]??={wall:w.wall,source:w.old};
   assert.equal(wall.wall,w.wall);
   assert(wall.source===w.old);
   wall[key]=w.best;
  }
 }
 return data;
}

export function results(items,orders){
 const docs=[],unresolved=[],picked=[];
 const cases=items.map(({id,reserve})=>{
  const first=read(root+'first/'+id+'.json'),doc=read(root+'test/'+id+'.json');
  const methods=choices(first,doc.rows,orders[id]);
  docs.push(doc);
  const all=first.indices.map(i=>first.rows[i]).concat(doc.rows);
  const extra=Object.fromEntries(Object.entries(methods).map(([k,m])=>[k,m.second.map(r=>doc.rows.indexOf(r))]));
  picked.push({id,extra,successes:doc.rows.flatMap((r,i)=>r.ok?[i]:[]),initial:first.indices.length});
  if(!methods.best.row)unresolved.push({id,reasons:[...new Set(all.map(r=>r.reason))],blocked:doc.blocked});
  return {id,reserve,baseA:first.base.a,methods};
 });
 const brier={};
 for(const name of ['old','control','net']){
  brier[name]=reliability(docs,read(root+(name==='net'?'':name+'/')+'scores.json'));
 }
 const main=cases.filter(x=>!x.reserve);
 return {...summarize(cases),withoutReserve:summarize(main).methods,unresolved,picked,brier,
  baseA:cases.reduce((sum,c)=>sum+c.baseA,0)/cases.length,
  firstWins:cases.filter(c=>c.methods.net.row&&!c.methods.net.second.length).length};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const orders=read(root+'order.json'),items=panel(),step=process.argv[2];
 if(step==='frames')await each(items,item=>{
  const id=item.id;
  save(root+'frames/'+id+'.json',frame(item,read(root+'first/'+id+'.json'),read(root+'test/'+id+'.json'),orders[id]));
 });
 else if(step==='stats')save(root+'results.json',results(items,orders));
 else{
  assert.equal(step,'assemble');
  const cases=items.map(({id})=>read(root+'frames/'+id+'.json'));
  const {methods}=read(root+'results.json');
  for(const [k,m] of Object.entries(methods))assert.deepEqual(cases.filter(c=>c.methods[k].ok).map(c=>c.id),m.fullIds);
  save(root+'gallery.json',{cases});
 }
}
