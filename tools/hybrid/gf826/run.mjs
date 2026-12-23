import './install.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const old=await import('../gf825/run.mjs');
const {boxes,consistent,pillar,screen}=await import('./guard.mjs');
const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {extendedLight}=await import('../gf824/shadows.mjs');
const {lossOf}=await import('../gf820/scan.mjs');
const {projectFor}=old;
export {projectFor,boxes,consistent};
export const root='outputs/gf826/';
const build=p=>generate(lib,structuredClone(p.input));

export function panel(training){
 const test=Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:root+'series/source/houses/'+id});
  return {id:'621-'+id,key:old.outline(house.plan.pts),house,project:house.project};
 });
 assert.equal(new Set(test.map(t=>t.key)).size,48);
 return training?old.split([...old.panel(true),...old.panel(false)],test):test;
}

export function extend(rows,ids,parts){
 const seen=new Set(),anchors=[];
 for(const {wall,opening,id} of parts.filter(p=>screen(p.id))){
  const key=[wall,opening,id],tag=key.join('/');
  if(!seen.has(tag)){seen.add(tag);anchors.push(key);}
 }
 const codes=ids.concat(parts.map(p=>p.id));
 const shade=codes.some(screen),pilaster=codes.some(pillar);
 const out=[],extra=[];
 for(const row of rows){
  const walls=[...new Set(row.changes.map(([w])=>w))];
  const touched=parts.filter(p=>walls.includes(p.wall));
  const features={...row.features,shadeParts:touched.filter(p=>screen(p.id)).length,
   pilasterParts:touched.filter(p=>pillar(p.id)).length,shade:+shade,pilaster:+pilaster,
   neighbour183:+codes.includes(183),linkShade:0,linkPilaster:0};
  out.push({...row,features});
  if(!shade&&!pilaster)continue;
  const repair={walls:[],...row.repair,link:{walls,shade,pilaster,anchors}};
  extra.push({...row,repair,features:{...features,linkShade:+shade,linkPilaster:+pilaster},
   rule:row.rule+1});
 }
 return out.concat(extra);
}

export function menu(item){
 const doc=old.menu(item),p=item.project;
 return {...doc,rows:extend(doc.rows,p.input.decor?.items??[],build(p).decor.parts)};
}

function thirdLight(h,plan){
 return extendedLight({...h,platforms:h.platforms.concat(boxes(h))},plan);
}

export function measure(item,doc){
 const labeled=old.measure(item,doc);
 if(!labeled.rows.some(r=>r.ok))return labeled;
 const base=build(item.project),plan=item.house.plan;
 let light;
 for(const [i,r] of labeled.rows.entries()){
  if(!r.ok)continue;
  const h=build(projectFor(item.project,r));
  if(!consistent(base,h)){
   labeled.rows[i]={...doc.rows[i],ok:false,reason:'Смещение пилястр или неполное покрытие окна'};
   continue;
  }
  if(!r.features.shade&&!r.features.pilaster){r.third=r.shadow;continue;}
  light??=thirdLight(base,plan);
  const diff=lossOf(light,thirdLight(h,plan));
  if(diff.loss>1e-6)labeled.rows[i]={...doc.rows[i],ok:false,reason:'Тени новых семейств снизили свет в комнате '+diff.room};
  else r.third=diff.loss;
 }
 return labeled;
}

// Only reuse frozen labels for houses without any of the new solids.
function train(item,doc){
 if(doc.rows.some(r=>r.repair?.link))return measure(item,doc);
 const cache=read(old.root+(item.id.startsWith('611-')?'test/':'train/')+item.id+'.json');
 assert.equal(cache.key,item.key);
 assert.equal(cache.id,item.id);
 assert.equal(cache.rows.length,doc.rows.length);
 const rows=doc.rows.map((r,i)=>{
  const c=cache.rows[i];
  for(const k of ['changes','extra','repair','rule'])assert.deepEqual(r[k],c[k]);
  for(const [k,v] of Object.entries(c.features))assert.equal(r.features[k],v);
  return {...c,...r,...(c.ok?{third:c.shadow}:{})};
 });
 return {...doc,rows,base:cache.base};
}

export function orders(doc,scores){
 const prior=old.orders(doc,scores);
 const minimal=indices=>[...indices].sort((a,b)=>doc.rows[a].extra-doc.rows[b].extra);
 return {direct:prior.direct,rule:minimal(prior.rule),net:minimal(prior.net),raw:prior.net};
}

function main(){
 const [step,part='0',count='1']=process.argv.slice(2);
 assert(['train','menu','test','order'].includes(step));
 assert(Number.isInteger(+count)&&Number.isInteger(+part)&&+part>=0&&+part<+count);
 const items=panel(step==='train');
 if(step==='order'){
  assert(!existsSync(root+'order.json')&&!existsSync(root+'test'));
  const scores=read(root+'scores.json');
  assert.deepEqual(Object.keys(scores).sort(),items.map(i=>i.id).sort());
  const order={};
  for(const item of items){
   const doc=read(root+'menu/'+item.id+'.json');
   assert.deepEqual(doc,menu(item));
   order[item.id]=orders(doc,scores[item.id]);
  }
  save(root+'order.json',order);
  return;
 }
 mkdirSync(root+step,{recursive:true});
 for(const [i,item] of items.entries()){
  if(i%+count!==+part)continue;
  const path=root+step+'/'+item.id+'.json';
  assert(!existsSync(path));
  const doc=menu(item);
  if(step==='test'){
   assert.deepEqual(doc,read(root+'menu/'+item.id+'.json'));
   assert.deepEqual(orders(doc,read(root+'scores.json')[item.id]),read(root+'order.json')[item.id]);
  }
  const labeled=step==='menu'?doc:step==='train'?train(item,doc):measure(item,doc);
  save(path,labeled);
  console.log(item.id,labeled.rows.length);
 }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
