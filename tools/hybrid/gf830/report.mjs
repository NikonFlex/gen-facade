import {root,panel,measure,read,methods,trace,category} from './run.mjs';
import {projectFor,save,panel as previous} from '../gf829/data.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

export function result(doc,order){
 const {id,rows,base}=doc,first=rows[order.first];
 assert(rows.length?!!first:order.first===-1);
 const second=trace(order,first);
 const retry=first?.ok===false&&rows.length>1;
 for(const m of methods){
  const i=second[m];
  assert(Number.isInteger(i)&&(retry?i!==order.first&&!!rows[i]:i===-1));
 }
 const rest=rows.filter((_,i)=>i!==order.first);
 const possible=rows.some(r=>r.ok);
 return {id,possible,empty:!first,baseA:base.a,first:order.first,second,
  cause:first?.ok===false?category(first.reason):null,
  mixed:retry&&possible&&rest.some(r=>!r.ok),rows};
}

const sum=(xs,f)=>xs.reduce((s,x)=>s+f(x),0);
function outcome(d,m){
 const first=d.rows[d.first];
 const next=m?d.rows[d.second[m]]:null;
 return {row:first?.ok?first:next?.ok?next:null,recovered:!!next?.ok,
  attempts:Number(!!first)+Number(!!next)};
}

function stats(docs,m){
 const cases=docs.map(d=>({...outcome(d,m),id:d.id,baseA:d.baseA}));
 const ok=cases.filter(x=>x.row);
 return {full:ok.length,rollback:docs.length-ok.length,meanS:100*ok.length/docs.length,
  meanA:sum(cases,x=>x.row?.a??x.baseA)/docs.length,extra:sum(ok,x=>x.row.extra),
  withoutExtra:ok.filter(x=>!x.row.extra).length,attempts:sum(cases,x=>x.attempts),
  recovered:ok.filter(x=>x.recovered).map(x=>x.id)};
}

function paired(docs,m){
 const wins=[],losses=[],diff=[];
 for(const d of docs){
  const a=outcome(d,'feedback'),b=outcome(d,m);
  if(a.row&&!b.row)wins.push(d.id);
  if(!a.row&&b.row)losses.push(d.id);
  if(d.second.feedback!==d.second[m])diff.push(d.id);
 }
 return {wins,losses,ties:docs.length-wins.length-losses.length,diff};
}

const entries=(keys,f)=>Object.fromEntries(keys.map(k=>[k,f(k)]));
export function summarize(docs){
 assert(docs.length&&new Set(docs.map(x=>x.id)).size===docs.length);
 const failed=docs.filter(x=>x.cause);
 return {houses:docs.length,rows:sum(docs,d=>d.rows.length),empty:docs.filter(d=>d.empty).length,
  possible:docs.filter(d=>d.possible).length,mixed:docs.filter(d=>d.mixed).map(d=>d.id),
  first:stats(docs),methods:entries(methods,m=>stats(docs,m)),
  paired:entries(methods.filter(m=>m!=='feedback'),m=>paired(docs,m)),
  causes:Object.fromEntries(Object.entries(Object.groupBy(failed,d=>d.cause)).map(([k,v])=>[k,v.length])),
  recoverable:failed.filter(x=>x.possible).map(x=>x.id)};
}

async function verifyReserve(){
 const {pickBest,addSitesHalf}=await import('./reserve.mjs');
 const {halfMenu}=await import('../gf827/half.mjs');
 const {generate}=await import('../fresh/synth/core.mjs');
 const {lib}=await import('../gf88/scan.mjs');
 const byId={};
 for(const item of previous()){
  const prior=read('outputs/gf829/test/'+item.id+'.json');
  if(prior.rows.some(r=>r.ok))continue;
  const d=read(root+'reserve/'+item.id+'.json');
  const h=generate(lib,structuredClone(item.project.input));
  const {blocked,rows}=halfMenu(item,h);
  const clean={id:item.id,key:item.key,blocked,rows:addSitesHalf(h,rows)};
  const replay=measure(item,clean);
  assert.deepEqual(replay.base,prior.base);
  assert.deepEqual(d,{...replay,best:pickBest(replay.rows)});
  const best=d.rows[d.best];
  byId[item.id]={prior:[...new Set(prior.rows.map(r=>r.reason))],screen:prior.blocked,
   attempts:rows.length===0?0:d.rows.length,rejections:[...new Set(d.rows.filter(r=>!r.ok).map(r=>r.reason))],
   best:d.best,extra:best?.extra,a:best?.a,baseA:prior.base.a};
 }
 assert.equal(Object.keys(byId).length,19);
 return byId;
}

async function drawings(item,d){
 const {render}=await import('../gf823/render.mjs');
 const images=new Map();
 function get(index){
  if(!images.has(index)){
   const p=index<0?item.project:projectFor(item.project,d.rows[index]);
   images.set(index,render(item.id,item.project,p));
  }
  return images.get(index);
 }
 const sides=entries(methods,m=>{
  const win=outcome(d,m).row;
  return get(win?d.rows.indexOf(win):-1);
 });
 return sides.feedback.map(({wall,old},i)=>({wall,old,...entries(methods,m=>{
  assert.equal(sides[m][i].old,old);
  return sides[m][i].best;
 })}));
}

export async function galleryCase(item,doc,d){
 const {side}=await import('../gf829/report.mjs');
 const {collectDetails}=await import('../gf827/details.mjs');
 const indices=[...new Set([d.first,...Object.values(d.second)])].filter(i=>i>=0);
 const details=collectDetails([item],()=>({...doc,rows:indices.map(i=>d.rows[i])}))[d.id];
 function attempt(i){
  // GF8.29 formats wall numbers and identifies missing parts. No probability in this experiment.
  const info=side(doc,i<0?undefined:i,{[i]:{}},details[indices.indexOf(i)]);
  return {index:i,ok:info.ok,a:info.ok?info.a:null,extra:d.rows[i]?.extra??0,
   action:info.action,reason:info.reason};
 }
 return {id:d.id,baseA:d.baseA,possible:d.possible,first:attempt(d.first),
  methods:entries(methods,m=>d.second[m]<0?null:attempt(d.second[m])),walls:await drawings(item,d)};
}

async function main(){
 const [step,shard='0',count='1']=process.argv.slice(2);
 assert(['summary','frames','assemble'].includes(step));
 const file=root+(step==='summary'?'results':'gallery')+'.json';
 const items=panel(),order=read(root+'order.json');
 const frame=id=>root+'frames/'+id+'.json';
 if(step==='assemble'){
  assert(!existsSync(file));
  return save(file,{cases:items.map(item=>read(frame(item.id)))});
 }
 const docs=[];
 if(step==='frames')mkdirSync(root+'frames',{recursive:true});
 for(const [i,item] of items.entries()){
  if(step==='frames'&&i%+count!==+shard)continue;
  const doc=read(root+'test/'+item.id+'.json');
  assert(doc.id===item.id&&doc.key===item.key);
  const d=result(doc,order[item.id]);
  docs.push(d);
  if(step==='frames'){
   assert(!existsSync(frame(item.id)));
   save(frame(item.id),await galleryCase(item,doc,d));
   console.log(item.id);
  }
 }
 if(step==='summary'){
  assert(!existsSync(file));
  const series=entries(['651','661'],s=>summarize(docs.filter(d=>d.id.startsWith(s))));
  save(file,{...summarize(docs),series,reserve:await verifyReserve()});
 }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await main();
