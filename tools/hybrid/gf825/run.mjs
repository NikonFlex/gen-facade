import '../gf824/install.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {features,ruleScore} from './features.mjs';

const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {check31}=await import('../fresh/synth/check31.mjs');
const {isRefusalError}=await import('../gf6/engine.mjs');
const {evaluate}=await import('../gf8/engine.mjs');
const {start,widthGain}=await import('../gf822/run.mjs');
const {catalogue,expand}=await import('../gf823/catalogue.mjs');
const {checkChanges}=await import('../gf823/run.mjs');
const {quality}=await import('../gf823/quality.mjs');
const {protect}=await import('../gf824/run.mjs');
const {extendedLight}=await import('../gf824/shadows.mjs');
const {roomLight}=await import('../gf820/light.mjs');
const {lossOf}=await import('../gf820/scan.mjs');
const {screen}=await import('../gf810/menu.mjs');

export const root='outputs/gf825/';
const build=p=>generate(lib,structuredClone(p.input));
const eps=1e-6;
const fail=reason=>({ok:false,reason});

// Identify congruent polygons independently of origin, winding and right-angle rotation.
export function outline(pts){
 const keys=[];
 for(const a of [-1,1])for(const b of [-1,1])for(const swap of [false,true]){
  const p=pts.map(([x,y])=>swap?[a*y,b*x]:[a*x,b*y]);
  for(let i=0;i<p.length;i++){
   const shift=p.slice(i).concat(p.slice(0,i));
   const v=shift.map(([x,y])=>[+(x-p[i][0]).toFixed(6),+(y-p[i][1]).toFixed(6)]);
   keys.push(JSON.stringify(v),JSON.stringify([v[0],...v.slice(1).reverse()]));
  }
 }
 return keys.sort()[0];
}

export function split(train,test){
 const seen=new Set(test.map(t=>t.key));
 assert.equal(seen.size,test.length,'Повтор контура в тесте');
 return train.filter(t=>{
  if(seen.has(t.key))return false;
  seen.add(t.key);
  return true;
 });
}

function series(folder,number){
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:'outputs/'+folder+'/series/source/houses/'+id});
  return {id:number+'-'+id,key:outline(house.plan.pts),house,project:house.project};
 });
}

export function panel(training){
 const test=series('gf825',611);
 const train=split([19,20,21].flatMap(n=>series('gf8'+n,391+10*n)),test);
 return training?train:test;
}

export function modes(h,changes){
 const touched=new Set(changes.map(([w])=>w));
 const walls=ids=>[...new Set(h.decor.parts.filter(p=>touched.has(p.wall)&&ids.includes(p.id))
  .map(p=>p.wall))].sort((a,b)=>a-b);
 const spacing=walls([13,17]),boards=walls([47,48]),fold=walls([45,47,48]);
 const modes=[null];
 for(const row of [[],spacing]){
  if(row.length)modes.push({walls:row,spacing:true,boards:false,fold:false});
  for(const [type,where] of [['boards',boards],['fold',fold]]){
   if(!where.length)continue;
   modes.push({walls:[...new Set([...row,...where])].sort((a,b)=>a-b),
    spacing:!!row.length,boards:type==='boards',fold:type==='fold'});
  }
  if(!spacing.length)break;
 }
 return modes;
}

export function ordering(values){
 assert(values.every(Number.isFinite));
 return values.map((_,i)=>i).sort((a,b)=>values[b]-values[a]||a-b);
}

export function menu(item){
 const h=build(item.project);
 const {blocked,total,variants}=catalogue(item.project,h);
 const rows=[];
 for(const geometry of variants.slice(0,3)){
  for(const repair of modes(h,geometry.changes)){
   const v={...geometry,repair};
   rows.push({...v,features:features(h,v),rule:ruleScore(h,v)});
  }
 }
 return {id:item.id,key:item.key,total,blocked,geometries:variants.length,rows};
}

export function projectFor(before,{changes,repair}){
 const p=expand(before,changes);
 if(repair){
  const original=changes.map(([w,i])=>[w,i,before.input.fixed[w][i].width]);
  p.input.gf824={...repair,original};
 }
 return p;
}

function inspect(state,row){
 const {ctx,before,living,base}=state;
 const p=projectFor(ctx.project,row);
 const {gf824,...input}=p.input;
 checkChanges(ctx.project,{...p,input},living,row);
 assert.deepEqual(screen(before,p),[]);
 const h=build(p);
 assert.deepEqual(h.walls.map(w=>w.openings),input.fixed);
 assert.deepEqual(h.planes,before.planes);
 assert.deepEqual(h.colors,before.colors);
 assert.equal(widthGain(before,h,living),100);
 if(gf824)assert.deepEqual(h.c.gf824,gf824);
 const reason=protect(before,h);
 if(reason)return fail(reason);
 check31(h);
 const ev=evaluate({...ctx,evalCache:new Map()},p,['window','decor']);
 if(!ev.ok)return fail(ev.reason);
 assert(ev.changed&&ev.hash!==ctx.base.hash);
 const q=quality(state,base,h,ev.signals);
 if(!q.ok)return fail(q.reason);
 const rays=ev.signals.privateRays;
 if(rays>ctx.base.signals.privateRays)return fail('Ухудшилась приватность');
 const light=roomLight(h,ctx.house.plan),loss=lossOf(state.light,light);
 if(loss.loss>eps)return fail('Снижение света в комнате '+loss.room);
 state.fullLight??=extendedLight(before,ctx.house.plan);
 const full=extendedLight(h,ctx.house.plan),shadow=lossOf(state.fullLight,full);
 if(shadow.loss>eps)return fail('Потеря света при учёте теней в комнате '+shadow.room);
 return {ok:true,reason:'',a:q.a,hash:ev.hash,rays,loss:loss.loss,shadow:shadow.loss,flags:q.flags};
}

export function trial(state,row){
 try{return inspect(state,row);}
 catch(err){
  if(!isRefusalError(err)||err.message.includes('Неизвестный параметр'))throw err;
  return fail(err.message);
 }
}

export function measure(item,doc){
 const state=start(item);
 const rows=doc.rows.map(row=>({...row,...trial(state,row)}));
 return {...doc,base:{a:state.base.a,hash:state.base.hash,rays:state.ctx.base.signals.privateRays},rows};
}

export function orders(doc,scores){
 assert.equal(scores.length,doc.rows.length);
 return {direct:doc.rows.map((_,i)=>i),rule:ordering(doc.rows.map(r=>r.rule)),net:ordering(scores)};
}

function main(){
 const [step,part='0',count='1']=process.argv.slice(2);
 assert(['train','menu','test'].includes(step));
 assert(Number.isInteger(+count)&&Number.isInteger(+part)&&+part>=0&&+part<+count);
 const dir=root+step+'/';
 mkdirSync(dir,{recursive:true});
 for(const [i,item] of panel(step==='train').entries()){
  if(i%+count!==+part)continue;
  const path=dir+item.id+'.json';
  assert(!existsSync(path),'Существующий результат '+item.id);
  const doc=menu(item);
  if(step==='test'){
   assert.deepEqual(doc,read(root+'menu/'+item.id+'.json'));
   const scores=read(root+'scores.json')[item.id];
   assert.deepEqual(orders(doc,scores),read(root+'order.json')[item.id]);
  }
  const labeled=step==='menu'||(step==='train'&&!doc.rows.length)?doc:measure(item,doc);
  save(path,labeled);
  console.log(item.id,labeled.rows.length);
 }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
