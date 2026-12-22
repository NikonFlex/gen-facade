import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {issuesFor} from '../gf82/limits.mjs';
import {save} from '../gf82/run.mjs';
import {jobs,route,order,pick,play,actual,preserve} from './policy.mjs';

const root='outputs/gf85/';
const read=name=>JSON.parse(readFileSync(root+name+'.json'));
const methods=['rules','solo','team','visual','hybrid'];
const avg=(xs,f)=>xs.reduce((s,x)=>s+f(x),0)/xs.length;
const count=(xs,f)=>xs.filter(f).length;
const round=x=>Math.round(x*1e5)/1e5;

export function explain(reason) {
 return issuesFor(reason).map(item=>{
  if(item.id!=='unknown')return item;
  const why=item.why;
  const custom=[
   [/^Нет связного выпуска на стенах/, 'no-path','Не найден путь стока','Проверить выпуск на указанных стенах или изменить направление ската.'],
   [/^Парапет обязателен/,'parapet','Обязательный парапет','Сохранить парапет и подобрать совместимую конструкцию.'],
   [/^Не хватает деталей новой кровли/,'details','Неполный комплект кровли','Проверить применимость недостающих деталей.'],
   [/^Пересечение вентиляции/,'vent-hit','Пересечение вентиляции','Развести стояки и примыкания.'],
   [/^Утрачены исходные детали/,'lost','Не сохранились детали','Согласовать замену или оставить исходный вариант.']
  ].find(([re])=>re.test(why));
  if(!custom)return item;
  const [,id,label,next]=custom;
  return {id,label,next,why};
 });
}

function decide(job,doc,vis,rounds) {
 const g=route(job.text);
 const rules={g,steps:order[g].slice(0,4)};
 rules.pick=pick(doc.groups[g],rules.steps);
 function neural(mode,visual=false) {
  const key=job.id+'-'+mode;
  const [family,a,b]=rounds.map(r=>r[key].pick);
  const familyIndex=family-1;
  const critique=t=>vis.projects[t.hash].margin[familyIndex];
  return play(doc.groups[familyIndex],familyIndex,[a,b],visual?critique:null);
 }
 const solo=neural('solo'),team=neural('team'),visual=neural('team',true);
 assert.deepEqual(team.steps.slice(0,3),visual.steps.slice(0,3));
 return {rules,solo,team,visual,hybrid:team.g===g?visual:rules};
}

export function scales(rows,steps) {
 const before=pick(rows.map(t=>({...t,a:t.a6})),steps);
 const after=pick(rows,steps);
 assert.ok(Math.abs(rows[before].s-rows[after].s)<=1e-6);
 return {before,after,changed:rows[before].hash!==rows[after].hash,gain:rows[after].a-rows[before].a};
}

function review(choice,doc,target) {
 const rows=doc.groups[choice.g],t=rows[choice.pick],base=rows[0];
 assert.equal(choice.steps.length,4);
 assert.equal(new Set(choice.steps).size,4);
 assert.ok(choice.steps.every(i=>i>0&&i<rows.length));
 assert.ok(t.ok);
 const score=row=>actual(row,target,base);
 const s=score(t);
 const reachable=Math.max(...rows.filter(r=>r.ok).map(score));
 const unusedA=rows[pick(rows,choice.steps,false)];
 const failures=t.rules.flatMap((r,i)=>r.pass===false?[i]:[]);
 const added=failures.filter(i=>base.rules[i].pass!==false);
 return {...choice,protectedPick:preserve(rows,choice.steps),scales:scales(rows,choice.steps),s,a:t.a,a6:t.a6,hash:t.hash,correct:choice.g===target,reachable,
  perceived:t.s,failures,added,changedByA:t.hash!==unusedA.hash,
  refused:count(choice.steps,i=>!rows[i].ok),rollback:t.hash===base.hash};
}

export function compare(records,key,other) {
 const pairs=records.map(r=>[r.runs[key],r.runs[other]]);
 const wins=count(pairs,([a,b])=>a.s>b.s+1e-6);
 const losses=count(pairs,([a,b])=>a.s<b.s-1e-6);
 return {wins,losses,ties:pairs.length-wins-losses,changed:count(pairs,([a,b])=>a.hash!==b.hash),
  differentLast:count(pairs,([a,b])=>a.g!==b.g||a.steps.at(-1)!==b.steps.at(-1)),
  deltaS:round(avg(pairs,([a,b])=>a.s-b.s)),deltaA:round(avg(pairs,([a,b])=>a.a-b.a))};
}

function summary(records,method) {
 const runs=records.map(r=>r.runs[method]);
 const n=runs.length;
 const a=round(avg(runs,r=>r.a)),s=round(avg(runs,r=>r.s));
 const available=avg(records,r=>r.ceiling);
 const reachable=avg(runs,r=>r.reachable);
 const original=avg(records,r=>r.baseS);
 return {n,s,a,a6:round(avg(runs,r=>r.a6)),gain:round(s-original),correct:count(runs,r=>r.correct),
  full:count(runs,r=>r.s>=100-1e-6),cleanFull:count(runs,r=>r.s>=100-1e-6&&r.a===100),
  rollback:count(runs,r=>r.rollback),changedByA:count(runs,r=>r.changedByA),
  protectedChanges:count(runs,r=>r.pick!==r.protectedPick),differentFromSix:count(runs,r=>r.scales.changed),newIssues:count(runs,r=>r.added.length),refused:runs.reduce((v,r)=>v+r.refused,0),
  losses:[100-available,available-reachable,reachable-avg(runs,r=>r.s)].map(round),
  byRule:Array.from({length:12},(_,i)=>count(runs,r=>r.failures.includes(i))),
  byGoal:jobs.map((_,g)=>{
   const group=records.filter(r=>r.target===g).map(r=>r.runs[method]);
   return {full:count(group,r=>r.s>=100-1e-6),s:round(avg(group,r=>r.s)),correct:count(group,r=>r.correct)};
  })};
}

function checkVisual(doc,vision) {
 assert.equal(doc.id,vision.id);
 for(const t of doc.groups.flat().filter(t=>t.ok)) {
  const {views,margin}=vision.projects[t.hash];
  assert.equal(views.length,4);
  for(let i=0;i<3;i++) {
   const value=avg(views,v=>vision.images[v.key][2*i]-vision.images[v.key][2*i+1]);
   assert.ok(Math.abs(value-margin[i])<1e-7);
  }
 }
}

function report() {
 const texts=read('jobs'),gold=read('gold');
 const rounds=[1,2,3].map(i=>read('round'+i));
 const houses={},visions={};
 const reasons={},log=[['house','family','option','ok','s','a','reason','issues','hash']];
 const audit=readFileSync(root+'audit.jsonl','utf8').trim().split('\n').map(l=>JSON.parse(l));
 assert.equal(audit.length,30);
 let visualCount=0;
 for(let i=1;i<=30;i++) {
  const id='h'+String(i).padStart(2,'0');
  const doc=read('rows/'+id),vision=read('vision/'+id);
  assert.equal(doc.id,id);
  checkVisual(doc,vision);
  visualCount+=Object.keys(vision.images).length;
  assert.deepEqual(audit[i-1],{id,replayed:count(doc.groups.flat(),t=>t.ok)});
  houses[id]=doc;
  visions[id]=vision;
  doc.groups.forEach((xs,g)=>xs.forEach((t,index)=>{
   if(!t.ok) {
    t.issues=explain(t.reason);
    assert.ok(t.issues.length);
    for(const item of t.issues)reasons[item.id]=(reasons[item.id]??0)+1;
   }
   if(index)log.push([id,jobs[g],index,t.ok,t.s,t.a,t.reason,t.issues?.map(x=>x.id),t.hash]);
  }));
 }
 assert.equal(texts.length,90);
 const records=texts.map(job=>{
  const doc=houses[job.house];
  const choices=decide(job,doc,visions[job.house],rounds);
  const target=gold[job.id]-1;
  const runs=Object.fromEntries(methods.map(m=>[m,review(choices[m],doc,target)]));
  const rows=doc.groups[target];
  const ceiling=Math.max(...rows.filter(t=>t.ok).map(t=>t.s));
  return {...job,target,runs,ceiling,baseS:rows[0].s,protectedPick:preserve(rows,order[target]),scales:scales(rows,order[target])};
 });
 for(const key of Object.keys(houses)) assert.deepEqual(records.filter(r=>r.house===key).map(r=>r.target).sort(),[0,1,2]);
 const results={
  protectedChanges:records.filter(r=>r.scales.after!==r.protectedPick).map(r=>r.id),
  catalogueChanged:records.filter(r=>r.scales.changed).map(r=>r.id),
  baseS:round(avg(records,r=>r.baseS)),baseA:round(avg(Object.values(houses),h=>h.groups[0][0].a)),
  ceiling:round(avg(records,r=>r.ceiling)),possible:count(records,r=>r.ceiling>=100-1e-6),
  attempts:log.length-1,refused:count(log,r=>r[3]===false),reasons,visualCount,
  replayed:audit.reduce((s,r)=>s+r.replayed,0),
  methods:Object.fromEntries(methods.map(m=>[m,summary(records,m)])),
  teamVsSolo:compare(records,'team','solo'),visualVsTeam:compare(records,'visual','team'),
  hybridVsRules:compare(records,'hybrid','rules'),fallback:count(records,r=>r.runs.rules.g!==r.runs.team.g)
 };
 const decisions=[['job','house','request','target','method','group','actions','winner','s','a','ceiling','newIssues','hash','oldPick','protectedPick']];
 for(const r of records)for(const [m,v] of Object.entries(r.runs)) decisions.push([
  r.id,r.house,r.text,jobs[r.target],m,jobs[v.g],v.steps,v.pick,v.s,v.a,r.ceiling,v.added.map(x=>x+1),v.hash,v.scales.before,v.protectedPick]);
 const tsv=rows=>rows.map(row=>row.map(x=>String(x??'')||'-').join('\t')).join('\n')+'\n';
 writeFileSync(root+'trials.tsv',tsv(log));
 writeFileSync(root+'decisions.tsv',tsv(decisions));
 save(root+'results.json',results);
 mkdirSync(root+'web',{recursive:true});
 save(root+'web/data.json',{houses,records,results});
 console.log(JSON.stringify(results));
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) report();
