import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {install} from '../gf821/install.mjs';

install();
const {panel}=await import('../gf821/run.mjs');
const {start,trial:priorTrial,protectedParts,widthGain}=await import('../gf822/run.mjs');
const {catalogue,expand}=await import('./catalogue.mjs');
const {quality}=await import('./quality.mjs');
const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const {evaluate}=await import('../gf8/engine.mjs');
const {isRefusalError}=await import('../gf6/engine.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {check31}=await import('../fresh/synth/check31.mjs');
const {screen}=await import('../gf810/menu.mjs');
const {checkShutters}=await import('../gf822/shutters.mjs');
const {rank}=await import('../gf822/menu.mjs');
const {facts}=await import('../gf819/surface.mjs');
const {score}=await import('../gf819/scan.mjs');
const {lossOf}=await import('../gf820/scan.mjs');
const {roomLight}=await import('../gf820/light.mjs');

const EPS=1e-6;
const build=project=>generate(lib,structuredClone(project.input));
const fail=reason=>({ok:false,reason});

export function pick(old,rows,local=false){
 const options=[old,...rows.filter(r=>!local||!r.remote)];
 return options[rank(options.map(r=>({...r,edits:r.extra})))];
}

export function checkChanges(prior,project,living,{changes,extra}){
 const changed=new Set(changes.map(pair=>pair.join('/')));
 assert.equal(changed.size,changes.length);
 assert(living.length && living.every(pair=>changed.has(pair.join('/'))));
 assert.equal(extra,changes.length-living.length);
 const original=structuredClone(project);
 for(const [w,i] of changes){
  const o=original.input.fixed[w][i],base=prior.input.fixed[w][i];
  assert(o.kind==='window'&&Math.abs(o.width-base.width-.1)<EPS);
  o.width=base.width;
 }
 assert.deepEqual(original,prior);
 const walls=new Set(living.map(([w])=>w));
 return changes.some(([w])=>!walls.has(w));
}

export function prepare(item,doc){
 assert.equal(doc.id,item.id);
 assert.equal(doc.key,item.key);
 const state=start(item);
 const row=doc.rows[doc.picks.best];
 const replay=priorTrial(state,row.option);
 assert.deepEqual(replay.row,row);
 assert.deepEqual(replay.project,doc.project);
 assert(row.ok&&[0,100].includes(row.width));
 if(!row.width)assert.deepEqual(doc.project.input.fixed,item.project.input.fixed);
 return {state,prior:doc.project,before:replay.h,old:{...row,extra:0}};
}

function inspect({state,old,before},project){
 const {ctx,living}=state,opt=old.option;
 const {fixed}=project.input;
 assert.deepEqual(screen(before,project),[]);
 const h=build(project);
 assert.deepEqual(h.walls.map(w=>w.openings),fixed);
 assert.deepEqual(h.c.fixed,fixed);
 assert.deepEqual(h.colors,before.colors);
 assert.deepEqual(h.planes,before.planes);
 assert.equal(widthGain(before,h,living),100);
 const reason=protectedParts(before,h);
 if(reason)return fail(reason);
 // Rebuild without the new shutters, keeping the proposed sizes and finish.
 let mid=h;
 if(opt.code){
  const raw=structuredClone(project);
  raw.input.decor=structuredClone(ctx.project.input.decor);
  delete raw.input.gf821;
  mid=build(raw);
  const lost=protectedParts(state.before,mid);
  if(lost)return fail(lost);
 }
 const shutters=checkShutters(state,mid,h,opt);
 if(!shutters.ok)return shutters;
 assert.deepEqual(shutters.selected,old.selected);
 const finish=score('plaster',facts(h));
 if(finish.s<old.finish-EPS)return fail('Снизился балл отделки. '+finish.reason);
 check31(h);
 const ev=evaluate(ctx,project,['window','theme','material','decor']);
 if(!ev.ok)return fail(ev.reason);
 assert(ev.changed&&ev.hash!==old.hash);
 const q=quality(state,old,h,ev.signals);
 if(!q.ok)return fail(q.reason);
 const light=roomLight(h,ctx.house.plan);
 const initial=lossOf(state.light,light),previous=lossOf(old.light,light);
 for(const [comparison,source] of [[initial,'исходником'],[previous,'предыдущим решением']]){
  if(comparison.loss>5+EPS)return fail('Потеря света более 5% в комнате '+comparison.room+' в сравнении с '+source);
 }
 return {ok:true,reason:'',width:100,finish:finish.s,shutters:shutters.shutters,
  s:(100+finish.s+shutters.shutters)/3,a:q.a,flags:q.flags,hash:ev.hash,
  light,loss:initial.loss,priorLoss:previous.loss,area:shutters.area,selected:shutters.selected};
}

export function trial(env,variant){
 const {changes,extra}=variant;
 const project=expand(env.prior,changes);
 const remote=checkChanges(env.prior,project,env.state.living,variant);
 let result;
 try{result=inspect(env,project);}
 catch(err){
  if(!isRefusalError(err)||err.message.includes('Неизвестный параметр'))throw err;
  result=fail(err.message);
 }
 return {row:{changes,extra,remote,...result},project:result.ok?project:null};
}

export function run(item,doc){
 const env=prepare(item,doc),{old,before,prior}=env;
 const {total,blocked,variants}=old.width===100?{total:0,blocked:{},variants:[]}:catalogue(prior,before);
 const rows=variants.map(v=>trial(env,v).row);
 const best=pick(old,rows),local=pick(old,rows,true);
 const status=old.width===100?'prior':best===old?'blocked':'gain';
 const project=best===old?prior:expand(prior,best.changes);
 return {id:item.id,key:item.key,status,old,local,best,total,blocked,rows,project};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',count='1']=process.argv.slice(2);
 const dir='outputs/gf823/rows/';
 mkdirSync(dir,{recursive:true});
 for(const [i,item] of panel().entries()){
  if(i%+count!==+part)continue;
  const path=dir+item.id+'.json';
  assert(!existsSync(path),'Дом уже проверен '+item.id);
  const doc=run(item,read('outputs/gf822/rows/'+item.id+'.json'));
  save(path,doc);
  console.log(item.id,doc.status,doc.rows.length,doc.best.extra);
 }
}
