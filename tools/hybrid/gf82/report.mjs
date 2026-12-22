import assert from 'node:assert/strict';
import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual} from 'node:util';
import {choose,requests,score} from './choice.mjs';
import {issuesFor,RULES} from './limits.mjs';
import {save} from './run.mjs';
import {roofEvidence} from './evidence.mjs';
import {load} from '../fresh/world33/cases.mjs';
import {DEFAULT_SITE} from '../gf5/measure.mjs';

const root='outputs/gf82';
const methods=['base','direct','customer','weighted','pareto'];
const mean = a=>a.reduce((x,y)=>x+y,0)/a.length;
const pick = (job,m)=>job.trials[m==='base'?0:job.picks[m]];
const tally = list=>{
 const counts={};
 for (const id of list) counts[id]=(counts[id]||0)+1;
 return Object.fromEntries(Object.entries(counts).sort((a,b)=>b[1]-a[1]));
};

export function validate(job) {
 const {trials}=job;
 const selection=choose(trials);
 for (const key of Object.keys(selection)) assert.deepEqual(job[key],selection[key]);
 for (const t of trials) {
  if (!t.ok) {
   assert.ok(t.reason.trim() && t.s===null && t.a===null);
   continue;
  }
  const metrics=score(job.id,t,trials[0].signals);
  for (const key of Object.keys(metrics)) assert.deepEqual(t[key],metrics[key]);
 }
}

const unmet={
 roof:[
  ['Нужна другая скатная крыша','Выбранный вариант оставляет исходную крышу.','Проверить геометрию, совместимые детали и водоотвод по отклонённым пробам.'],
  ['Нет дерева у двери','Вход не охвачен видимой вставкой из дерева.','Выделить зону входа и повторить проверку отделки.']],
 color:[['Палитра не совпадает','Не все пять цветов соответствуют Falu Red.','Проверить индивидуальные цвета и смену палитры.']],
 garden:[
  ['Прирост света меньше 5%','Фактический минимум в гостиной ниже цели.','Проверить причины отказа расширений, затем попробовать другую раскладку.'],
  ['Сад не изменён на японский','Целевой стиль и эффект на плане не подтверждены.','Проверить доступность сада и планировку участка.']],
};
unmet.color.push(unmet.roof[1]);

function missing(job,index,part) {
 const [label,why,next]=unmet[job.id][part];
 const t=job.trials[index];
 const candidates=job.trials.filter(r=>r.ok);
 const best=Math.max(...candidates.map(r=>r.parts[part].points));
 const gain=best>t.parts[part].points?'Этот пункт лучше выполнен в другом варианте.':
  'Проверенное меню исчерпано. Другие решения возможны.';
 const failures=[...new Set(job.trials.filter(r=>!r.ok).flatMap(r=>issuesFor(r.reason).map(i=>i.label)))];
 const detail=failures.length && best<t.parts[part].max?' Ограничения в пробах задания — '+failures.join(', ')+'.':'';
 return {id:job.id+'-'+part,label,type:'недобор по просьбе',why:why+' '+gain+detail,next};
}

function advice(t) {
 const remarks=[
  ['В углах есть замечания к отступам.','Проверить привязки окон к краям стен.'],
  ['Есть замечания к ширине простенков.','Проверить зазоры между проёмами.'],
  ['Есть замечания к пропорциям окон.','Проверить ширину и высоту проёмов.'],
  [t.facts.missingWalls?.length?'Нет выпусков на стенах '+t.facts.missingWalls.join(', ')+'.':'Не найдены нижние кромки.',
   'Нужна отдельная проверка водоотвода.'],
  ['Исходный пояс вне вставки не подтверждён полностью.','Сверить материал и восстановить границы пояса.'],
  ['Различие цветов у входа ниже порога 0,10 или не измерено.','Оценить вход с улицы и уточнить допустимость смены оттенка.'],
 ];
 return t.rules.flatMap(({label,pass},i)=>pass?[]:[{id:'rule-'+i,label,type:'рекомендация',
  why:remarks[i][0],next:remarks[i][1]}]);
}

export function diagnostics(job,index) {
 const t=job.trials[index];
 const issues=issuesFor(t.reason);
 if (!t.ok) return issues;
 const gaps=t.parts.flatMap((p,i)=>p.points<p.max?[missing(job,index,i)]:[]);
 return [...issues,...gaps,...advice(t)];
}

function applicable(t) {
 const rules=t.rules.filter((_,i)=>(i!==4||t.facts.hasBelt)&&(i!==5||t.facts.hasAccent));
 return 100*rules.filter(r=>r.pass).length/rules.length;
}

function totals(jobs,m) {
 const rows=jobs.map(j=>pick(j,m));
 return {n:rows.length,s:mean(rows.map(t=>t.s)),a:mean(rows.map(t=>t.a)),
  applicableA:mean(rows.map(applicable)),
  deltaS:mean(jobs.map(j=>pick(j,m).s-j.trials[0].s)),
  deltaA:mean(jobs.map(j=>pick(j,m).a-j.trials[0].a)),
  improved:jobs.filter(j=>pick(j,m).s>j.trials[0].s).length,
  full:rows.filter(t=>t.s===100).length,
  partial:rows.filter(t=>t.s>0&&t.s<100).length,
  none:rows.filter(t=>t.s===0).length,
  lowerS:jobs.filter(j=>pick(j,m).s<pick(j,'customer').s).length,
  aDown:jobs.filter(j=>pick(j,m).a<j.trials[0].a).length,
  allRules:rows.filter(t=>t.a===100).length,
  fullAllRules:rows.filter(t=>t.s===100&&t.a===100).length,
  ruleMisses:tally(rows.flatMap(r=>r.rules.filter(x=>!x.pass).map(x=>x.label))),
 };
}

export function summary(jobs) {
 assert.ok(jobs.length);
 const trials=jobs.flatMap(j=>j.trials.slice(1));
 const refusals=trials.filter(t=>!t.ok);
 const issues=refusals.map(t=>issuesFor(t.reason));
 const unknown=issues.flat().filter(x=>x.id==='unknown');
 const byJob=jobs.flatMap(j=>[...new Set(j.trials.filter(t=>!t.ok).flatMap(t=>issuesFor(t.reason).map(i=>i.id)))]);
 return {
  ...Object.fromEntries(methods.map(m=>[m,totals(jobs,m)])),
  trials:trials.length,refused:refusals.length,explained:issues.filter(a=>a.length&&a.every(i=>i.id!=='unknown')).length,
  reasons:tally(issues.flat().map(x=>x.id)),byJob:tally(byJob),unknown:tally(unknown.map(i=>i.why)),
  changedByA:jobs.filter(j=>j.withoutA!==j.picks.customer).length,
  gainFromA:mean(jobs.map(j=>pick(j,'customer').a-j.trials[j.withoutA].a)),
  moreThanOneTradeoff:jobs.filter(j=>new Set(j.front.map(i=>j.trials[i].s)).size>1).length,
 };
}

function group(houses) {
 const jobs=houses.flatMap(h=>h.jobs);
 return {...summary(jobs),byRequest:Object.fromEntries(Object.keys(requests).map(id=>
  [id,summary(jobs.filter(j=>j.id===id))]))};
}

function loadSeries(code,n) {
 const houses=[];
 for (let k=1;k<=n;k++) {
  const id=code+'-h'+String(k).padStart(2,'0');
  const h=JSON.parse(readFileSync(root+'/rows/'+id+'.json','utf8'));
  assert.equal(h.id,id);
  assert.deepEqual(h.jobs.map(j=>j.id),Object.keys(requests));
  for (const j of h.jobs) {
   validate(j);
   assert.equal(j.text,requests[j.id]);
  }
  houses.push(h);
 }
 return houses;
}

function annotate(lib,house) {
 const evidence=roofEvidence(lib,house);
 for (const job of house.jobs) {
  job.trials.forEach((t,i)=>{
   const details=job.id==='roof'?evidence[i]:{};
   t.issues=diagnostics(job,i).map(issue=>{
    if (details[issue.id]) return {...issue,why:details[issue.id]};
    const room=t.reason.match(/(?:свет|лучи) комнаты ([^;]+)/);
    if (room && issue.id.endsWith('-room')) return {...issue,why:issue.why+' Помещение '+room[1]+'.'};
    return issue;
   });
  });
 }
}

export function ledger(houses) {
 const lines=[['house','request','trial','label','ok','S','A','methods','fields','reason','issues','hash']];
 for (const h of houses) for (const j of h.jobs) {
  j.trials.forEach((t,i)=>{
   const methods=Object.keys(j.picks).filter(k=>j.picks[k]===i);
   lines.push([h.id,j.id,i,t.label,t.ok,t.s,t.a,methods.join(','),t.fields?.join(','),
    t.reason,t.issues.map(x=>x.id).join(','),t.hash||'-']);
  });
 }
 return lines.map(row=>row.map(v=>String(v??'').replace(/[\r\n\t]/g,' ')).join('\t')).join('\n')+'\n';
}

function main() {
 const known=loadSeries('471',48);
 const fresh=loadSeries('481',12);
 const houses=[...known,...fresh];
 const duplicates=fresh.filter(h=>known.some(b=>isDeepStrictEqual(h.project.input,b.project.input)));
 const results={known:group(known),fresh:group(fresh),duplicates:duplicates.map(h=>h.id)};
 const {lib}=load(DEFAULT_SITE);
 for (const h of houses) annotate(lib,h);
 const formats={known:results.known.customer,fresh:results.fresh.customer};
 mkdirSync(root+'/web',{recursive:true});
 save(root+'/results.json',results);
 writeFileSync(root+'/web/trials.tsv',ledger(houses));
 save(root+'/web/data.json',{houses,summary:formats});
 save(root+'/web/rules.json',RULES);
 console.log(formats,results.known.unknown,results.fresh.unknown);
}
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) main();
