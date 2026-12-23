import {panel,root,projectFor} from './run.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {choose} from './choice.mjs';
import {describe,explainCase} from '../gf827/gallery.mjs';

const {read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const {findRoom,roundMeters}=await import('../gf5/geometry.mjs');
const {render}=await import('../gf823/render.mjs');
const {collectDetails}=await import('../gf827/details.mjs');

export function changes(before,after,cm,extra,room=findRoom){
 const {fixed,rooms,level}=before.input;
 let other=0;
 const walls=fixed.map((openings,w)=>openings.flatMap((o,i)=>{
  const next=after.input.fixed[w][i];
  const shift=roundMeters(next.u-o.u);
  if(next.width===o.width){
   assert.equal(shift,0);
   return [];
  }
  assert.equal(o.kind,'window');
  assert(cm>0&&roundMeters(next.width-o.width)===cm/100);
  assert.equal(Math.abs(shift),cm===5 ? .025 : 0);
  const living=room(rooms,level,w,o).use==='living';
  if(!living)other++;
  return [{opening:i+1,living,from:o.width,to:next.width,shift}];
 }));
 assert.equal(other,extra);
 return walls;
}

export function summarize(cases){
 const ids=fn=>cases.filter(fn).map(c=>c.id);
 for(const {minimal:m,quality:q,oldCm} of cases){
  assert(m.cm===q.cm&&m.cm>=oldCm);
  assert(m.extra<=q.extra&&q.a>=m.a-1e-6);
  if(m.extra<q.extra)assert(q.a>m.a+1e-6);
 }
 const stats=key=>{
  const rows=cases.map(c=>c[key]);
  const sum=f=>rows.reduce((n,r)=>n+f(r),0);
  const count=cm=>rows.filter(r=>r.cm===cm).length;
  return {full:count(10),partial:count(5),rollback:count(0),meanS:sum(r=>10*r.cm)/rows.length,
   meanA:sum(r=>r.a)/rows.length,extra:sum(r=>r.extra)};
 };
 return {houses:cases.length,gains:ids(c=>c.minimal.cm>c.oldCm),
  alternatives:ids(c=>c.minimal.extra!==c.quality.extra),minimal:stats('minimal'),quality:stats('quality')};
}

function comparison(item,previous,priorDetails){
 const {id,project}=item;
 const doc=read(root+'rows/'+id+'.json'),old=read('outputs/gf827/test/'+id+'.json');
 assert.equal(doc.id,id);
 assert.deepEqual(doc.picks,choose(doc));
 const oldIndex=choose(old).quality;
 assert.equal(previous.cm,old.rows[oldIndex]?.cm??0);
 const walls=previous.walls.map(w=>({wall:w.wall,old:w.old,changes:{}}));
 const cache=new Map([[oldIndex,previous.walls]]);
 function side(key){
  const idx=doc.picks[key],r=doc.rows[idx];
  const next=r?projectFor(project,r):project;
  if(!cache.has(idx))cache.set(idx,render(id,project,next));
  const images=cache.get(idx),cm=r?.cm??0,extra=r?.extra??0;
  const diffs=changes(project,next,cm,extra);
  assert.equal(diffs.length,walls.length);
  for(const [w,wall] of walls.entries()){
   assert.equal(wall.wall,w+1);
   assert(images[w].old===wall.old,id+' исходный чертёж изменился');
   wall[key]=images[w].best;
   wall.changes[key]=diffs[w];
   if(diffs[w].length)assert.notEqual(wall[key],wall.old);
  }
  let repair=r?describe(r.repair):'Исходный дом';
  if(r?.repair?.sites)repair+=' · только на прежних местах';
  return {cm,a:r?.a??doc.base.a,extra,repair};
 }
 const minimal=side('minimal'),quality=side('quality');
 const more=doc.rows.slice(old.rows.length);
 const newDetails=more.length?collectDetails([item],()=>({...doc,rows:more}))[id]:[];
 const all=priorDetails.concat(newDetails.map(d=>({...d,index:d.index+old.rows.length})));
 assert.equal(all.length,doc.rows.length);
 const issues=explainCase(doc,all,minimal.cm?{row:{cm:minimal.cm}}:null);
 if(minimal.cm>previous.cm)issues.push('Помогло сохранение исходных мест установки деталей.');
 if(minimal.extra!==quality.extra){
  const a=doc.rows[doc.picks.minimal],b=doc.rows[doc.picks.quality];
  if(a.flags[8]===false&&b.flags[8]===true)issues.push('Дополнительные окна позволили выполнить рекомендацию по доле остекления.');
 }
 return {id,oldCm:previous.cm,baseA:doc.base.a,minimal,quality,issues,walls};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const prior=read('outputs/gf827/gallery.json');
 const previous=new Map(prior.cases.map(c=>[c.id,c]));
 const details=read('outputs/gf827/details.json');
 const cases=panel().map(item=>comparison(item,previous.get(item.id),details[item.id]));
 const results={};
 for(const [name,list] of Object.entries(Object.groupBy(cases,c=>c.id.slice(0,3)))){
  assert.equal(list.length,48);
  results[name]=summarize(list);
 }
 save(root+'results.json',results);
 save(root+'gallery.json',{cases});
 console.log(JSON.stringify(results));
}
