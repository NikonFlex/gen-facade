import assert from 'node:assert/strict';
import {existsSync, mkdirSync, renameSync, writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {load} from '../fresh/world33/cases.mjs';
import {DEFAULT_SITE,loadHouse} from '../gf5/measure.mjs';
import {createContext} from '../gf8/engine.mjs';
import {applyAction,ACTIONS} from '../gf8/actions.mjs';
import {applyPatch,computePatch} from '../gf8/gallery/patch.mjs';
import {options} from '../gf8/linked/options.mjs';
import {choose,requests,score} from './choice.mjs';
import {measure,withBelt} from './inspect.mjs';
import {issuesFor} from './limits.mjs';

const names = {gable:'Двускатная',hip:'Вальмовая',shed:'Односкатная',
 direct:'замена формы',compat:'подгонка скатов',compound:'составная форма',
 compound_no_fold:'составная без излома',no_fold:'без излома',compat_decor:'с доборами'};
const actions = new Map(ACTIONS.map(a=>[a.id,a]));
const edit = (p,id)=>applyAction(p,actions.get(id));
const entry = p=>edit(edit(p,'secondary_wood'),'finish_entry');
const roofs = p=>['gable','shed','hip'].filter(x=>x!==p.input.roof);
const red = p=>edit(p,'theme_7');
const garden = p=>edit(p,'garden_3');

function woodTrials({base,attempt,belt},job) {
 const p = entry(base);
 attempt('Дерево как второе покрытие',edit(base,'secondary_wood'));
 attempt('Привязка дерева ко входу',p);
 const preserved = base.input.finish==='base' ? belt(p) : null;
 if (preserved) attempt('Вставка с сохранением пояса',preserved);
 if (job==='color') {
  attempt('Только палитра Falu Red',red(base));
  attempt('Палитра и вставка у входа',red(p));
  if (preserved) attempt('Палитра, вставка и пояс',red(preserved));
 }
 return preserved;
}

function roofTrials(state,preserved) {
 for (const target of roofs(state.base)) {
  for (const {name,project} of options(state.base,target)) {
   const label = names[target]+' · '+names[name];
   state.attempt(label,project);
   const p = entry(project);
   const row = state.attempt(label+' и дерево у входа',p);
   if (preserved && row.ok) {
    const combined = structuredClone(p);
    combined.input.bands = structuredClone(preserved.input.bands);
    state.attempt(label+', вставка и пояс',combined);
   }
  }
 }
}

function gardenTrials({base,attempt}) {
 const steps = ['w+30','w+20','w+10','sill-10'];
 for (const step of steps) {
  const action = actions.get('window_living_'+step);
  let p;
  try {
   p = applyAction(base,action);
  } catch (e) {
   if (e.constructor!==Error || !['Нарушена граница комнаты','Недопустимая отметка подоконника',
    'Нет подходящих окон гостиной'].includes(e.message)) throw e;
   attempt(action.label+' и японский сад',null,e.message);
   attempt(action.label,null,e.message);
   continue;
  }
  attempt(action.label+' и японский сад',garden(p));
  attempt(action.label,p);
 }
 attempt('Только японский сад',garden(base));
}

function attemptData(ctx,job,project,raw) {
 assert.equal(typeof raw.ok,'boolean');
 const patch = project ? computePatch(ctx.project,project) : null;
 if (project) assert.deepEqual(applyPatch(ctx.project,patch),project);
 const fields = Object.entries(patch??{}).flatMap(([k,v])=>[...Object.keys(v.set),...v.del].map(f=>k+'.'+f));
 const data = {fields,patch,ok:raw.ok,hash:raw.hash??'',facts:raw.facts??null,signals:raw.signals??null};
 if (!raw.ok) {
  assert.ok(raw.reason?.trim());
  return {...data,reason:raw.reason,issues:issuesFor(raw.reason),patch:null,s:null,a:null,parts:[],rules:[]};
 }
 assert.ok(raw.hash && project);
 const reason = !fields.length?'unchanged':raw.hash===ctx.base.hash?'no-effect':'';
 return {...data,reason,issues:issuesFor(reason),...score(job,raw,ctx.base.signals)};
}

export function search(ctx,job,deps={measure,withBelt}) {
 const base = ctx.project;
 const trials = [];
 const seen = new Map();
 const attempt = (label,p,reason='')=>{
  const key = JSON.stringify(p);
  if (p && seen.has(key) && trials.length>1) return seen.get(key);
  const raw = p?deps.measure(ctx,p,job):{ok:false,reason};
  const trial = {label,...attemptData(ctx,job,p,raw)};
  if (!trials.length) Object.assign(trial,{reason:'',issues:[]});
  trials.push(trial);
  if (p) seen.set(key,trial);
  return trial;
 };
 attempt('Исходник',base);
 const state = {base,attempt,belt:p=>deps.withBelt(ctx,p)};
 if (job==='garden') gardenTrials(state);
 else {
  const roof = roofs(base)[0];
  const direct = job==='color'?red(base):edit(base,'roof_'+roof);
  const label = job==='color'?'Falu Red':names[roof]+' крыша';
  attempt(label+' и второе покрытие из дерева',edit(direct,'secondary_wood'));
  const preserved = woodTrials(state,job);
  if (job==='roof') roofTrials(state,preserved);
 }
 return {id:job,text:requests[job],trials,...choose(trials)};
}

export function context(lib,id) {
 const [series,house] = id.split('-');
 const root = series==='471'?'gf7/series471':'gf82/series481';
 assert.match(id,/^(471|481)-h\d{2}$/);
 return createContext(lib,loadHouse({id:house,dir:'outputs/'+root+'/source/houses/'+house}));
}

export function save(path,data) {
 const tmp = path+'.'+process.pid+'.tmp';
 writeFileSync(tmp,JSON.stringify(data)+'\n');
 renameSync(tmp,path);
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
 const {lib}=load(DEFAULT_SITE);
 const root=process.env.GF82_ROWS || 'outputs/gf82/rows';
 mkdirSync(root,{recursive:true});
 for (const id of process.argv.slice(2)) {
  const path=root+'/'+id+'.json';
  assert.ok(!existsSync(path),path+' существует');
  const ctx=context(lib,id);
  const jobs=Object.keys(requests).map(job=>search(ctx,job));
  save(path,{id,project:ctx.project,jobs});
  console.log(id, jobs.map(j=>[j.trials.length,j.trials[j.picks.customer].s]));
 }
}
