import './install.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';

const {panel}=await import('../gf821/run.mjs');
const {prepare,checkChanges}=await import('../gf823/run.mjs');
const {expand}=await import('../gf823/catalogue.mjs');
const {quality}=await import('../gf823/quality.mjs');
const {diffDecorParts,TARGET_REASON}=await import('../gf823/details.mjs');
const {lib,read}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const {evaluate}=await import('../gf8/engine.mjs');
const {isRefusalError}=await import('../gf6/engine.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {check31}=await import('../fresh/synth/check31.mjs');
const {screen}=await import('../gf810/menu.mjs');
const {widthGain,protectedParts}=await import('../gf822/run.mjs');
const {checkShutters}=await import('../gf822/shutters.mjs');
const {rank}=await import('../gf822/menu.mjs');
const {facts}=await import('../gf819/surface.mjs');
const {score}=await import('../gf819/scan.mjs');
const {lossOf}=await import('../gf820/scan.mjs');
const {roomLight}=await import('../gf820/light.mjs');

const {extendedLight}=await import('./shadows.mjs');
const EPS=1e-6;
const build=p=>generate(lib,structuredClone(p.input));
const fail=reason=>({ok:false,reason});

export function plans({lost,added}){
 const diff=[...lost,...added].filter(d=>[13,17,45,47,48].includes(d.code));
 const walls=[...new Set(diff.map(d=>d.wall-1))].sort((a,b)=>a-b);
 if(!walls.length)return [];
 const spacing=diff.some(d=>[13,17].includes(d.code));
 const boards=diff.some(d=>[47,48].includes(d.code));
 const fold=boards||diff.some(d=>d.code===45);
 const modes=[];
 if(boards||!fold)modes.push({walls,spacing,boards,fold:false});
 if(fold)modes.push({walls,spacing,boards:false,fold:true});
 return modes;
}

export function choose(rows){
 return rank(rows.map(r=>({...r,edits:r.extra})));
}

export function guard(old,next,baseRays){
 for(const k of ['finish','shutters','a','loss','priorLoss','rays'])assert(Number.isFinite(next[k]));
 assert(Number.isFinite(baseRays));
 if(next.loss>EPS||next.priorLoss>EPS)return 'Снижение освещённости в комнате';
 if(next.rays>baseRays)return 'В спальни проходит больше лучей с улицы';
 if(next.a+EPS<old.a)return 'Снизилась доля выполненных рекомендаций';
 if(next.finish+EPS<old.finish)return 'Снизился балл отделки';
 if(next.shutters+EPS<old.shutters)return 'Снизилось покрытие ставнями';
 return '';
}

export function protect(before,h){
 const reason=protectedParts(before,h);
 if(reason)return reason;
 const colors=model=>model.decor.parts.map(p=>JSON.stringify([p.wall,p.opening,p.id,p.color])).sort();
 if(!same(colors(before),colors(h)))return 'Изменился цвет деталей';
 if(!same(before.decor.rooftop,h.decor.rooftop))return 'Изменился декор на крыше';
 return '';
}

function inspect(env,project){
 const {state,old,before}=env;
 const {ctx,living}=state,opt=old.option;
 const h=build(project);
 assert.deepEqual(h.walls.map(w=>w.openings),project.input.fixed);
 assert.deepEqual(h.c.fixed,project.input.fixed);
 assert.deepEqual(h.colors,before.colors);
 assert.deepEqual(h.planes,before.planes);
 assert.equal(widthGain(before,h,living),100);
 const reason=protect(before,h);
 if(reason)return fail(reason===TARGET_REASON?diffDecorParts(before.decor,h.decor).note:reason);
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
 if(!shutters.ok)return fail(shutters.reason);
 if(!same(shutters.selected,old.selected))return fail('Изменились окна со ставнями');
 check31(h);
 const ev=evaluate({...ctx,evalCache:new Map()},project,['window','theme','material','decor']);
 if(!ev.ok)return fail(ev.reason);
 assert(ev.changed&&ev.hash!==old.hash);
 const q=quality(state,old,h,ev.signals);
 if(!q.ok)return fail(q.reason);
 const light=roomLight(h,ctx.house.plan);
 const initial=lossOf(state.light,light),previous=lossOf(old.light,light);
 const finish=score('plaster',facts(h)).s;
 const result={width:100,finish,shutters:shutters.shutters,s:(100+finish+shutters.shutters)/3,
  a:q.a,flags:q.flags,hash:ev.hash,light,loss:initial.loss,priorLoss:previous.loss,
  rays:ev.signals.privateRays,area:shutters.area,selected:shutters.selected};
 const violation=guard(old,result,ctx.base.signals.privateRays);
 if(violation)return {...fail(violation),loss:initial,priorLoss:previous};
 env.initialLight??=extendedLight(state.before,ctx.house.plan);
 env.previousLight??=extendedLight(before,ctx.house.plan);
 const current=extendedLight(h,ctx.house.plan);
 const shadows={current,initial:env.initialLight,previous:env.previousLight,
  initialLoss:lossOf(env.initialLight,current),previousLoss:lossOf(env.previousLight,current)};
 if(Math.max(shadows.initialLoss.loss,shadows.previousLoss.loss)>EPS){
  return {...fail('Потеря света с учётом дополнительных теней'),shadows};
 }
 result.shadows=shadows;
 assert(result.s>old.s);
 return {ok:true,reason:'',...result};
}

function attempts(item,prev){
 const rows=[],projects=[];
 if(prev.best.width===100)return {rows,projects};
 const env=prepare(item,read('outputs/gf822/rows/'+item.id+'.json'));
 assert.deepEqual(prev.project,env.prior);
 assert.deepEqual(prev.best,env.old);
 for(const [source,variant] of prev.rows.entries()){
  if(variant.reason!==TARGET_REASON)continue;
  const {changes,extra}=variant;
  const project=expand(env.prior,changes);
  checkChanges(env.prior,project,env.state.living,variant);
  assert.deepEqual(screen(env.before,project),[]);
  const unmodified=build(project);
  assert.equal(protectedParts(env.before,unmodified),TARGET_REASON);
  const diff=diffDecorParts(env.before.decor,unmodified.decor);
  for(const repair of plans(diff)){
   const candidate=structuredClone(project);
   const original=changes.map(([w,i])=>[w,i,env.prior.input.fixed[w][i].width]);
   candidate.input.gf824={...repair,original};
   let result;
   try{result=inspect(env,candidate);}
   catch(err){
    if(!isRefusalError(err)||err.message.includes('Неизвестный параметр'))throw err;
    result=fail(err.message);
   }
   rows.push({source,changes,extra,repair,...result});
   projects.push(candidate);
  }
 }
 return {rows,projects};
}

export function run(item){
 const {id,key}=item,prev=read('outputs/gf823/rows/'+id+'.json');
 assert.equal(prev.id,id);
 assert.equal(prev.key,key);
 const old=prev.best;
 assert(old.ok&&[0,100].includes(old.width));
 const {rows,projects}=attempts(item,prev);
 const winner=choose(rows);
 const status=old.width===100?'prior':winner<0?'blocked':'gain';
 return {id,status,old,rows,best:rows[winner]??old,project:projects[winner]??prev.project};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',total='1']=process.argv.slice(2);
 const dir='outputs/gf824/rows/';
 mkdirSync(dir,{recursive:true});
 for(const [i,item] of panel().entries()){
  if(i%+total!==+part)continue;
  const path=dir+item.id+'.json';
  assert(!existsSync(path),'Дом уже проверен '+item.id);
  const doc=run(item);
  save(path,doc);
  console.log(item.id,doc.status,doc.rows.length,doc.best.extra);
 }
}
