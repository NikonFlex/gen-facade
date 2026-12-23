import {prior,oldDoc,menu,enrich,measure,read,root,development,panel,each,category,save} from './base.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {existsSync} from 'node:fs';

const {expandSites}=await import('../gf829/data.mjs');
const {risks,riskScore}=await import('./risks.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {lib}=await import('../gf88/scan.mjs');
const {compareWall}=await import('../gf810/composition.mjs');
const {findRoom,roundMeters}=await import('../gf5/geometry.mjs');
const {screen}=await import('../gf810/menu.mjs');
const {buildGroups}=await import('../gf823/catalogue.mjs');
const {modes}=await import('../gf825/run.mjs');
const {features,ruleScore}=await import('../gf825/features.mjs');
const {extend}=await import('../gf826/run.mjs');
const {collectDetails}=await import('../gf827/details.mjs');
const {conflictFeatures}=await import('../gf829/features.mjs');
const offsets=[0,5,-5,10,-10];
const sumAbs=xs=>xs.reduce((s,n)=>s+Math.abs(n),0);

export function directions(centres,length){
 const axes=[...new Set(centres)];
 const patterns=new Map();
 function add(fn){
  const values=centres.map(fn).map(n=>n===0?0:n); // JSON has no signed zero.
  patterns.set(values.join(),values);
 }
 for(const v of offsets){
  add(()=>v);
  add(x=>v*Math.sign(length/2-x));
  for(const axis of axes)add(x=>x===axis?v:0);
  for(const u of offsets.slice(1))add(x=>x<length/2?v:u);
 }
 return [...patterns.values()];
}

function validRoom(c,w,o,p){
 const room=findRoom(c.rooms,c.level,w,o);
 return p.u-p.width/2>=room.from-1e-7&&p.u+p.width/2<=room.to+1e-7&&
  p.width*(p.t-p.b)>=o.width*(o.t-o.b)-1e-7;
}

function local(h,wall,picked,lift){
 const {level,floors}=h.c,w=h.walls[wall],orig=w.openings,valid=[];
 const centres=picked.map(x=>orig[x.index].u);
 const sills=picked.map(x=>x.living?lift:0);
 for(const shifts of directions(centres,w.length)){
  const next=orig.slice();
  const ok=picked.every(({index:i},j)=>{
   const o=orig[i];
   next[i]={...o,width:roundMeters(o.width+.1),u:roundMeters(o.u+shifts[j]/100),
    b:roundMeters(o.b+sills[j]/100)};
   return validRoom(h.c,wall,o,next[i]);
  });
  if(!ok||compareWall(orig,next,w,{level,floors,tolerance:h.r.axisTolerance}).length)continue;
  valid.push({wall,shifts,sills,next});
 }
 return valid;
}

function groupings(project){
 const {mandatory,aux}=buildGroups(project);
 assert(mandatory.length&&aux.length<31);
 const out=[];
 for(let mask=0;mask<2**aux.length;mask++){
  const picked=mandatory.concat(aux.filter((_,i)=>mask&(1<<i))).flatMap(g=>g.items)
   .sort((a,b)=>a.wall-b.wall||a.index-b.index);
  out.push({picked,extra:picked.filter(x=>!x.living).length});
 }
 return out.sort((a,b)=>a.extra-b.extra);
}

function adjustments(env,groups,lift){
 const {h,cache}=env;
 return Object.entries(groups).map(([wall,xs])=>{
  const delta=xs.some(x=>x.living)?lift:0;
  const key=[wall,delta,...xs.map(x=>x.index)].join();
  if(!cache.has(key))cache.set(key,local(h,+wall,xs,delta));
  return cache.get(key);
 });
}

// Use the first two rejections to locate affected walls. No later trial is consulted.
function feedback(item,doc){
 const clean=enrich(item,menu(item));
 assert.equal(clean.key,doc.key);
 const seen=prior(clean.rows,doc.rows);
 const attempts=seen.map(i=>({...clean.rows[i],reason:doc.rows[i].reason,ok:doc.rows[i].ok}));
 const focus=new Set(),causes=new Set();
 if(attempts.some(r=>r.ok))return null;
 const details=collectDetails([item],()=>({...clean,rows:attempts}))[item.id];
 for(const d of details){
  causes.add(category(d.reason));
  if(category(d.reason)==='privacy')focus.add(0);
  for(const p of [...d.lost??[],...d.added??[]])focus.add(p.wall-1);
 }
 return {focus,causes};
}

function combinations(env,lists){
 const picks=lists.map(list=>list[0]);
 const variants=[picks];
 for(const [i,list] of lists.entries()){
  for(const p of list.slice(1))variants.push(picks.with(i,p));
 }
 // Try coordinated inward/outward shifts on all flagged walls as well.
 for(const shift of offsets.slice(1)){
  variants.push(lists.map(list=>{
   const w=env.h.walls[list[0].wall];
   if(!env.focus.has(w.index))return list[0];
   return list.find(x=>x.shifts[0]===shift)??list[0];
  }));
 }
 return variants;
}

function assemble(env,group,choice){
 const fixed=env.item.project.input.fixed.slice();
 for(const x of choice)fixed[x.wall]=x.next;
 const shifts=choice.flatMap(x=>x.shifts),sills=choice.flatMap(x=>x.sills);
 if(!sumAbs(shifts)&&!sumAbs(sills))return;
 const changes=group.picked.map(x=>[x.wall,x.index]);
 const key=JSON.stringify([changes,shifts,sills]);
 if(env.seen.has(key))return;
 env.seen.add(key);
 const errors=screen(env.h,{input:{fixed}});
 if(errors.length){block(env,errors[0].rule);return;}
 const f=risks(env.h,fixed);
 if(f.gf31_geom_delta>0){block(env,'Геометрия простенков, углов или пропорций');return;}
 const moved=new Set(choice.filter(x=>x.shifts.some(Boolean)).map(x=>x.wall));
 const missed=[...env.focus].filter(w=>!moved.has(w)&&changes.some(pair=>pair[0]===w)).length;
 const row={adjust:true,cm:10,changes,extra:group.extra,shifts,sills};
 const score=riskScore(f)+missed*500+group.extra*20;
 env.valid.push({row,score,f:{...f,missed},fixed});
}

function block(env,key){env.blocked[key]=(env.blocked[key]??0)+1;}

function geometries(env){
 for(const group of groupings(env.item.project)){
  const walls=Object.groupBy(group.picked,x=>x.wall);
  for(const lift of [0,5,10,15,20]){
   const lists=adjustments(env,walls,lift);
   if(lists.some(xs=>!xs.length)){block(env,'Границы комнаты, площадь или композиция стены');continue;}
   for(const choice of combinations(env,lists))assemble(env,group,choice);
  }
  if(env.valid.length>=60)break;
 }
 return env.valid.sort((a,b)=>a.score-b.score);
}

function mount(env,g){
 const {h}=env,{fixed,row,f,score}=g;
 const walls=h.walls.map((w,i)=>({...w,openings:fixed[i].map((o,j)=>({...o,width:w.openings[j].width}))}));
 const view={...h,walls};
 const list=modes(h,row.changes).map(repair=>{
  const v={...row,repair};
  return {...v,features:{...features(view,v),...f},rule:ruleScore(view,v)+100*row.extra};
 });
 const variants=extend(list,h.c.decor?.items??[],h.decor.parts);
 const expanded=expandSites(h,variants).map(v=>{
  const features={...v.features,...conflictFeatures(view,v)};
  for(const c of ['decor','light','privacy','geometry','other'])features['cause_'+c]=+env.causes.has(c);
  const fold=features.cause_decor&&v.repair?.fold?45:0;
  return {...v,shifts:row.shifts,features,rule:v.rule+fold-score};
 });
 return expanded.sort((a,b)=>b.rule-a.rule);
}

export function propose(item,old){
 const context=feedback(item,old);
 const doc={id:item.id,key:item.key,blocked:{},rows:[]};
 if(!context)return doc;
 const h=generate(lib,structuredClone(item.project.input));
 const env={item,h,...context,cache:new Map(),seen:new Set(),blocked:doc.blocked,valid:[]};
 const groups=geometries(env);
 const lists=groups.slice(0,16).map(g=>mount(env,g));
 // Cover distinct geometries before spending slots on alternative installations.
 for(let i=0;i<8;i++){
  const more=lists.flatMap(list=>list[i]?[list[i]]:[]).sort((a,b)=>b.rule-a.rule);
  doc.rows.push(...more.slice(0,8-doc.rows.length));
  if(doc.rows.length===8||!more.length)break;
 }
 return doc;
}

export function orders(rows,scores){
 assert(rows.length===scores.length&&scores.every(s=>Number.isFinite(s.ok)&&s.ok>=0&&s.ok<=1));
 const rule=rows.map((r,i)=>i).sort((a,b)=>rows[b].rule-rows[a].rule||a-b);
 return {rule,net:[...rule].sort((a,b)=>scores[b].ok-scores[a].ok)};
}

async function main(){
 const step=process.argv[2];
 assert(['train','menu','order','test'].includes(step));
 const path=root+'order.json';
 if(step!=='test')assert(!existsSync(path)&&!existsSync(root+'test'));
 const items=step==='train'?development():panel();
 const scores=['order','test'].includes(step)?read(root+'scores.json'):null;
 if(scores)assert.deepEqual(Object.keys(scores).sort(),items.map(i=>i.id));
 if(step==='order'){
  const order={};
  for(const {id} of items)order[id]=orders(read(root+'menu/'+id+'.json').rows,scores[id]);
  save(path,order);
  return;
 }
 const frozen=step==='test'?read(path):null;
 await each(step,items,item=>{
  const doc=propose(item,oldDoc(item.id));
  if(step==='menu')return doc;
  if(frozen){
   assert.deepEqual(doc,read(root+'menu/'+item.id+'.json'));
   assert.deepEqual(orders(doc.rows,scores[item.id]),frozen[item.id]);
  }
  return measure(item,doc);
 });
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await main();
