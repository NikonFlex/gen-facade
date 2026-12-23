import './install.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';

export function label({walls,spacing,fold,boards},codes=[]){
 const notes=[];
 if(spacing){
  const parts=[codes.includes(13)&&'реек',codes.includes(17)&&'торцов балок'].filter(Boolean);
  notes.push('Скорректирован шаг '+(parts.join(' и ')||'реек или торцов балок'));
 }
 if(fold)notes.push('Створки ставней показаны сложенными');
 if(boards)notes.push('Ширина досок подогнана под проём, число досок сохранено');
 return notes.join('. ')+'. '+(walls.length===1?'Стена ':'Стены ')+walls.map(w=>w+1).join(', ')+'.';
}

function totals(rows){
 const mean=k=>rows.reduce((s,r)=>s+r[k],0)/rows.length;
 return {s:mean('s'),a:mean('a'),width:rows.filter(r=>r.width===100).length,
  full:rows.filter(r=>r.s>=100-1e-6).length,extra:rows.reduce((s,r)=>s+r.extra,0)};
}

export function summary(docs){
 assert(docs.length&&new Set(docs.map(d=>d.id)).size===docs.length);
 const gains=docs.filter(d=>d.status==='gain');
 for(const {old,best} of gains){
  assert(best.width===100&&old.width===0&&best.s>old.s&&best.a>=old.a-1e-6);
  assert(best.priorLoss<=1e-6&&best.loss<=1e-6);
  assert(best.shadows.initialLoss.loss<=1e-6&&best.shadows.previousLoss.loss<=1e-6);
 }
 const trials=docs.flatMap(d=>d.rows);
 return {old:totals(docs.map(d=>d.old)),best:totals(docs.map(d=>d.best)),
  tested:docs.filter(d=>d.rows.length).length,attempts:trials.length,passed:trials.filter(r=>r.ok).length,
  living:gains.reduce((s,d)=>s+d.best.changes.length-d.best.extra,0),
  noExtra:gains.filter(d=>!d.best.extra).length,
  gains:gains.map(d=>({id:d.id,mount:label(d.best.repair),extra:d.best.extra}))};
}

function reasons(doc,old){
 if(doc.status!=='blocked')return [];
 if(!doc.rows.length)return old.issues;
 const issues=doc.rows.map(r=>r.reason.split('По логу')[0].trim()
  .replace('обзор','Увеличилась видимость спальни с улицы')
  .replace('геометрия','нарушены ограничения геометрии')
  .replace('лучи комнаты','лучи с улицы в комнату')
  .replaceAll('; ',', ').replaceAll(': ',' — '));
 return [...new Set(issues)];
}

async function main(){
 const {save}=await import('../gf82/run.mjs');
 const {read}=await import('../gf88/scan.mjs');
 const {render}=await import('../gf823/render.mjs');
 const dir='outputs/gf824/';
 const prior=read('outputs/gf823/gallery.json').cases;
 assert.equal(prior.length,48);
 const docs=prior.map((c,i)=>{
  assert.equal(c.id,'601-h'+String(i+1).padStart(2,'0'));
  const doc=read(dir+'rows/'+c.id+'.json');
  assert.equal(doc.id,c.id);
  return doc;
 });
 const results=summary(docs);
 const details=read('outputs/gf823/details.json').rows;
 for(const gain of results.gains){
  const {best}=docs.find(d=>d.id===gain.id);
  const diff=details.find(r=>r.id===gain.id&&r.index===best.source);
  gain.mount=label(best.repair,[...diff.lost,...diff.added].map(r=>r.code));
 }
 const cases=docs.map((d,i)=>{
  const {id,status,old,best,project,rows}=d;
  const prev=read('outputs/gf823/rows/'+id+'.json');
  assert.deepEqual(prev.best,old);
  const c=prior[i];
  const walls=status==='gain'?render(id,prev.project,project):
   c.walls.map(w=>({wall:w.wall,old:w.best,best:w.best,changes:[]}));
  if(status==='gain'){
   assert.equal(walls.flatMap(w=>w.changes).length,best.changes.length);
   for(const w of walls)assert.equal(w.old,c.walls[w.wall-1].best);
  }else assert.deepEqual(project,prev.project);
  const pick=r=>({s:r.s,a:r.a});
  const repair=status==='gain'?results.gains.find(g=>g.id===id).mount:
   status==='prior'?'Расширение уже выполнено. Проект сохранён.':
   rows.length?'Адаптация не прошла проверку. Сохранено решение GF8.23.':
   'Для этого отказа в опыте нет подходящей правки. Сохранено решение GF8.23.';
  return {id,status,old:pick(old),best:pick(best),loss:best.loss,extra:status==='gain'?best.extra:0,
   attempts:rows.length,issues:reasons(d,c),walls,repair,repairWall:status==='gain'?best.repair.walls[0]+1:null};
 });
 save(dir+'results.json',results);
 save(dir+'gallery.json',{cases});
 console.log(results);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await main();
