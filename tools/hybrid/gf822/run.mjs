import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {install} from '../gf821/install.mjs';

install();
const {panel}=await import('../gf821/run.mjs');
const {menu,rank,widen}=await import('./menu.mjs');
const {frames}=await import('./frames.mjs');
const {checkShutters}=await import('./shutters.mjs');
const {quality}=await import('./quality.mjs');
const {lib}=await import('../gf88/scan.mjs');
const {save}=await import('../gf82/run.mjs');
const {generate}=await import('../fresh/synth/core.mjs');
const {check31}=await import('../fresh/synth/check31.mjs');
const {evaluate}=await import('../gf8/engine.mjs');
const {isRefusalError}=await import('../gf6/engine.mjs');
const {screen}=await import('../gf810/menu.mjs');
const {decorFlags}=await import('../gf811/decor.mjs');
const {structure}=await import('../gf817/confirm.mjs');
const {facts,makeProject}=await import('../gf819/surface.mjs');
const {score}=await import('../gf819/scan.mjs');
const {setup,attach,lossOf}=await import('../gf820/scan.mjs');
const {roomLight}=await import('../gf820/light.mjs');

const root='outputs/gf822/';
const build=p=>generate(lib,structuredClone(p.input));
const unchanged=o=>!o.cm&&!o.code&&!o.theme;
const fail=reason=>({ok:false,reason});

export function choose(rows){
 const base=rows.findIndex(r=>unchanged(r.option));
 assert(rows[base]?.ok);
 const single=(key,allowed)=>{
  const candidates=rows.map(r=>r.ok&&allowed(r.option)?{...r,s:r[key]}:null);
  return rows[rank(candidates)].option;
 };
 const {cm,group}=single('width',o=>!o.theme&&!o.code);
 const {theme}=single('finish',o=>!o.cm&&!o.code);
 const {code,scale,fold}=single('shutters',o=>!o.cm&&!o.theme);
 const solo=rows.findIndex(r=>same(r.option,{cm,group,theme,code,scale,fold}));
 assert(solo>=0);
 const accept=i=>rank([rows[base],rows[i]])===1?i:base;
 return {attempts:{first:0,solo},picks:{base,first:accept(0),solo:accept(solo),best:rank(rows)}};
}

export function protectedParts(before,mid){
 const groups=h=>h.decor.parts.map(p=>JSON.stringify([p.wall,p.opening,p.id])).sort();
 if(!same(groups(before),groups(mid)))return 'Изменился состав прежнего декора';
 if(decorFlags(before,mid).length)return 'Уменьшился зазор у ставней';
 const geometry=h=>JSON.stringify(h.decor.rooftop,(key,v)=>key==='color'?undefined:v);
 if(geometry(before)!==geometry(mid))return 'Изменились детали на крыше';
 const zones=h=>h.metrics.finishes.zones.map(z=>[z.wall,z.role,z.material,z.from,z.to,z.bottom,z.top,z.exposed>0]);
 return same(zones(before),zones(mid))?'':'Изменились зоны прежней отделки';
}

export function widthGain(before,h,living){
 assert(living.length);
 const gains=living.map(([w,i])=>h.walls[w].openings[i].width-before.walls[w].openings[i].width);
 return Math.max(0,Math.min(100,Math.round(1000*Math.min(...gains))));
}

function label({cm,group,theme,code,scale,fold}){
 return [cm&&(group?'Окна на стенах гостиных':'Окна гостиных')+' +'+cm+' см',
  theme&&'Штукатурка · '+lib.themes[theme].name,
  code&&(fold?'Сложенные ставни':code===45?'Филёнчатые ставни':'Дощатые ставни')+' '+scale*100+'%'
 ].filter(Boolean).join(' · ')||'Исходный дом';
}

function prepare(state,opt){
 const {ctx,before}=state;
 let p=widen(ctx.project,opt);
 if(opt.cm){
  const issues=screen(before,p);
  if(issues.length)return fail([...new Set(issues.map(x=>(x.wall?'Стена '+x.wall+' — ':'')+x.rule))].join('. '));
 }
 if(opt.theme)p=makeProject(p,{theme:opt.theme,material:'plaster',reduce:false},before);
 const mid=opt.cm||opt.theme?build(p):before;
 const reason=protectedParts(before,mid);
 if(reason)return fail(reason);
 const old=ctx.project.input;
 const fields=['material','theme','colors'].filter(k=>!same(old[k],p.input[k]));
 const windows=old.fixed.flatMap((xs,w)=>xs.filter((o,i)=>o.width!==p.input.fixed[w][i].width)).length;
 return {ok:true,mid,p,edits:fields.length+windows};
}

function lock(state,code){
 const {wall,before,ctx}=state,d=ctx.project.input.decor;
 if(d.forbid?.includes(code))return 'Запрет на эти ставни в проекте';
 if(d.required?.includes(code)||d.locks?.some(l=>l.id===code))return 'Защищённая деталь';
 if(before.decor.parts.some(p=>p.wall===wall&&[45,47].includes(p.id)))return 'Сохраняем существующий ряд ставней';
 if(before.decor.parts.some(p=>p.id===code))return 'Такие ставни уже установлены на другой стене';
 return '';
}

function evaluateOption(state,opt,cache){
 const {ctx,before,wall,living}=state;
 const key=[opt.cm,opt.group,opt.theme].join('/');
 if(!cache.has(key))cache.set(key,prepare(state,opt));
 const step=cache.get(key);
 if(!step.ok)return step;
 const {mid,p,edits}=step;
 let project=p,h=mid;
 if(opt.code){
  const reason=lock(state,opt.code);
  if(reason)return fail(reason);
  project=attach(p,opt,wall);
  if(opt.fold)project.input.gf821=opt.code;
  h=build(project);
 }
 const shutters=checkShutters(state,mid,h,opt);
 if(!shutters.ok)return shutters;
 check31(h);
 const ev=unchanged(opt)?{...ctx.base,ok:true}:evaluate(ctx,project,['window','theme','material','decor']);
 if(!ev.ok)return fail(ev.reason);
 const q=quality(state,h,ev.signals,project);
 if(!q.ok)return fail(q.reason);
 const light=unchanged(opt)?state.light:roomLight(h,ctx.house.plan);
 const {loss,room}=lossOf(state.light,light);
 if(loss>5+1e-6)return fail('Потеря света более 5% в комнате '+room);
 const width=widthGain(before,h,living);
 const finish=score('plaster',facts(h));
 const s=(width+shutters.shutters+finish.s)/3;
 return {ok:true,reason:'',label:label(opt),s,a:q.a,flags:q.flags,loss,room,light,
  width,shutters:shutters.shutters,finish:finish.s,finishIssue:finish.reason,
  selected:shutters.selected,area:shutters.area,hash:ev.hash,
  edits:edits+Number(!!opt.code)+Number(opt.fold),project,h};
}

export function trial(state,option,cache=new Map()){
 try{
  const {project,h,...result}=evaluateOption(state,option,cache);
  return {row:{...result,option},project,h};
 }catch(error){
  if(!isRefusalError(error)||error.message.includes('Неизвестный параметр'))throw error;
  return {row:{...fail(error.message),option}};
 }
}

export function start(item){
 const state=setup(item);
 state.living=structure(item.project,state.before).nodes.filter(n=>n.use==='living').map(n=>[n.wall,n.index]);
 return state;
}

export function run(item){
 const {id,key}=item,state=start(item),cache=new Map();
 const rows=menu(item.project).map(o=>trial(state,o,cache).row);
 const {picks,attempts}=choose(rows);
 const {base,first,best}=picks;
 assert.equal(rows[base].hash,state.ctx.base.hash);
 assert.equal(rows[base].a,state.base.a);
 const replay=index=>{
  const result=trial(state,rows[index].option);
  assert.deepEqual(result.row,rows[index]);
  return result;
 };
 const winner=replay(best);
 const firstH=first===best?winner.h:first===base?state.before:replay(first).h;
 const {code,fold}=rows[best].option;
 const eyes=frames(id,state.wall,state.before,firstH,winner.h,code,fold);
 assert.equal(eyes.samples.length,code?rows[best].selected.length:0);
 return {doc:{id,key,rows,picks,attempts,project:winner.project},eyes};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',total='1',limit='48']=process.argv.slice(2);
 for(const dir of ['rows','eyes'])mkdirSync(root+dir,{recursive:true});
 for(const [i,item] of panel().slice(0,+limit).entries()){
  if(i%+total!==+part)continue;
  const paths=['rows','eyes'].map(dir=>root+dir+'/'+item.id+'.json');
  assert(!paths.some(path=>existsSync(path)),item.id+' уже измерен');
  const {doc,eyes}=run(item);
  save(paths[0],doc);
  save(paths[1],eyes);
  console.log(doc.id,doc.rows.filter(r=>r.ok).length,doc.rows[doc.picks.best].s);
 }
}
