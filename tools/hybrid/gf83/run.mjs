import assert from 'node:assert/strict';
import {existsSync,mkdirSync,readFileSync} from 'node:fs';
import {isDeepStrictEqual as same} from 'node:util';
import {pathToFileURL} from 'node:url';
import {load} from '../fresh/world33/cases.mjs';
import {generate} from '../fresh/synth/core.mjs';
import {DEFAULT_SITE} from '../gf5/measure.mjs';
import {applyPatch,computePatch} from '../gf8/gallery/patch.mjs';
import {score} from '../gf82/choice.mjs';
import {withBelt} from '../gf82/inspect.mjs';
import {issuesFor} from '../gf82/limits.mjs';
import {context,save,search} from '../gf82/run.mjs';
import {check} from './check.mjs';

export const root='outputs/gf83';
export const methods=['strict','flow','trim','color'];
const shades=[['Сосна',8],['Медовая лиственница',9]];
export const read=file=>JSON.parse(readFileSync(file,'utf8'));

export function best(trials,indices) {
 const usable=indices.filter(i=>trials[i].ok===true);
 assert.ok(usable.length>0);
 return usable.sort((i,j)=>trials[j].s-trials[i].s||trials[j].a-trials[i].a||
  trials[i].fields.length-trials[j].fields.length||i-j)[0];
}

export function rank(trials) {
 const all=trials.map((_,i)=>i);
 const menu=all.filter(i=>!trials[i].paint);
 const strict=menu.filter(i=>trials[i].exception==='none');
 const flow=menu.filter(i=>['none','flow'].includes(trials[i].exception));
 return {strict:best(trials,strict),flow:best(trials,flow),trim:best(trials,menu),color:best(trials,all)};
}

export function compareControl(old,current) {
 let last=-1;
 for (const t of old) {
  const idx=current.findIndex(x=>x.label===t.label);
  assert.ok(idx>last,t.label);
  last=idx;
  const r=current[idx];
  assert.equal(r.ok&&r.exception==='none',t.ok,t.label);
  if (!t.ok) assert.equal(r.strictReason,t.reason);
  else for (const k of ['hash','s','a','facts','signals','patch']) assert.deepEqual(r[k],t[k],t.label);
 }
}

export function isolated(h,next) {
 if (h.colors.accent===next.colors.accent) return false;
 if (!same({...h.colors,accent:next.colors.accent},next.colors)) return false;
 const a=h.metrics.finishes.zones,b=next.metrics.finishes.zones;
 if (a.length!==b.length) return false;
 const changes=a.filter((z,i)=>z.color!==b[i].color);
 return changes.length===1 && changes[0].wall===0 && changes[0].material==='wood' &&
  changes[0].role==='accent' && changes[0].exposed>0;
}

function repaint(ctx,p,shade) {
 const project=structuredClone(p);
 project.input.colors={...project.input.colors,accent:ctx.lib.themes[shade].colors.accent};
 const before=generate(ctx.lib,structuredClone(p.input));
 const after=generate(ctx.lib,structuredClone(project.input));
 if (!isolated(before,after)) return {project,raw:{
  ok:false,reason:'shared-accent',exception:'none',strictReason:'',signals:null,facts:null,hash:'',
  evidence:{flow:null,lost:[],note:'Цвет входа общий с другими зонами или уже задан. Остальной фасад менять нельзя.'},
 }};
 // Only the colour whitelist changes. All geometry, lighting and comparison thresholds still refer to the original.
 const reference=structuredClone(ctx.project);
 reference.input.colors=project.input.colors;
 const raw=check({...ctx,project:reference},project);
 if (raw.ok) assert.ok(raw.facts.wood && raw.hash!==ctx.base.hash);
 return {project,raw};
}

function paintTrials(ctx,trials) {
 const winner=trials[rank(trials).trim];
 if (!winner.facts.wood||winner.facts.contrast) return;
 const parent=applyPatch(ctx.project,winner.patch);
 for (const [label,shade] of shades) {
  const {raw,project}=repaint(ctx,parent,shade);
  const patch=computePatch(ctx.project,project);
  assert.deepEqual(applyPatch(ctx.project,patch),project);
  const metrics=raw.ok?score('roof',raw,ctx.base.signals):{s:null,a:null,rules:[],parts:[]};
  const fields=[...Object.keys(patch.input.set),...patch.input.del].map(k=>'input.'+k);
  trials.push({...raw,...metrics,label:'Вставка · '+label,paint:shade,fields,patch:raw.ok?patch:null});
 }
}

function explain(t) {
 if (t.reason==='shared-accent') return [t.evidence.note];
 const issues=issuesFor(t.reason).map(r=>r.label+' — '+r.why+' '+r.next);
 if (t.exception!=='none') issues.push('Прежняя проверка отклонила пробу. Основание — '+
  issuesFor(t.strictReason).map(r=>r.label).join(', ')+'.');
 if (t.ok&&!t.facts.roofChanged) issues.push('Тип крыши остался прежним.');
 if (t.ok&&!t.facts.wood) issues.push('У входа нет отдельной деревянной вставки.');
 if (t.ok) for (const r of t.rules) if (!r.pass) issues.push('Замечание — '+r.label.toLowerCase()+'.');
 return issues;
}

export function runHouse(lib,id) {
 const ctx=context(lib,id);
 const prior=read('outputs/gf82/rows/'+id+'.json');
 assert.deepEqual(ctx.project,prior.project);
 const old=prior.jobs.find(j=>j.id==='roof');
 const extras=[];
 const {trials}=search(ctx,'roof',{withBelt,measure(c,p) {
  const raw=check(c,p);
  const {strictReason,exception,evidence}=raw;
  extras.push({strictReason,exception,evidence});
  return raw;
 }});
 assert.equal(extras.length,trials.length);
 trials.forEach((t,i)=>Object.assign(t,extras[i]));
 compareControl(old.trials,trials);
 paintTrials(ctx,trials);
 const picks=rank(trials);
 assert.equal(trials[picks.strict].hash,old.trials[old.picks.customer].hash);
 for (const t of trials) t.issues=explain(t);
 return {id,project:ctx.project,trials,picks};
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
 const {lib}=load(DEFAULT_SITE);
 const dir=process.env.GF83_ROWS||root+'/rows';
 mkdirSync(dir,{recursive:true});
 for (const id of process.argv.slice(2)) {
  const path=dir+'/'+id+'.json';
  assert.ok(!existsSync(path),path+' существует');
  const doc=runHouse(lib,id);
  save(path,doc);
  console.log(id,doc.trials.length,Object.values(doc.picks).map(i=>doc.trials[i].s));
 }
}
