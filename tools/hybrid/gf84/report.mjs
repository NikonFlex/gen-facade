import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,readdirSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {save} from '../gf82/run.mjs';
import {read} from '../gf83/run.mjs';
import {select} from './policy.mjs';

const root='outputs/gf84';
const modes=['prior','rise','vent','tint'];
const selected=(doc,k)=>doc.trials[doc.picks[k]];
const list=dir=>readdirSync(root+'/'+dir).sort();
const ids=Array.from({length:60},(_,i)=>(i<48?'471':'481')+'-h'+String(i%48+1).padStart(2,'0'));

export function validateAudit(ids,records) {
 assert.deepEqual(records.map(r=>r.id).sort(),ids);
 assert.ok(records.every(r=>r.ok===true&&r.selected===4&&r.replayed>=1&&r.replayed<=4));
 return records.reduce((s,r)=>s+r.replayed,0);
}

export function stats(houses) {
 return Object.fromEntries(modes.map((k,i)=>{
  const choices=houses.map(h=>selected(h,k));
  const avg=field=>choices.reduce((s,t)=>s+t[field],0)/choices.length;
  assert.ok(choices.every(t=>t.ok&&Number.isFinite(t.s)&&Number.isFinite(t.a)));
  const prev=modes[i-1];
  if(prev) houses.forEach((h,j)=>{
   const a=selected(h,prev),b=choices[j];
   assert.ok(b.s>a.s||b.s===a.s&&b.a>=a.a,h.id);
  });
  return [k,{n:houses.length,s:avg('s'),a:avg('a'),full:choices.filter(t=>t.s===100).length,
   cleanFull:choices.filter(t=>t.a===100&&t.s===100).length,
   weak:choices.filter(t=>t.facts.wood&&!t.facts.contrast).length,
   changed:prev?houses.filter(h=>h.picks[prev]!==h.picks[k]).map(h=>h.id):[]}];
 }));
}

function validate(h,id) {
 assert.equal(h.id,id);
 assert.equal(h.trials[0].phase,'base');
 assert.equal(h.trials[1].phase,'prior');
 const old=read('outputs/gf83/local/'+id+'.json');
 assert.equal(selected(h,'prior').hash,selected(old,'color').hash);
 let previous=-1;
 for(const t of h.trials) {
  const phase=modes.indexOf(t.phase);
  assert.ok(phase>=previous&&(phase>=0||t.phase==='base'));
  previous=phase;
  if(!t.ok) assert.ok(t.reason&&t.issues.length);
 }
 modes.forEach((k,i)=>{
  const prefix=h.trials.filter(t=>modes.indexOf(t.phase)<=i);
  assert.equal(select(prefix),h.picks[k]);
 });
 return h;
}

function ledger(houses) {
 const rows=[['house','trial','phase','label','ok','S','A','reason','exception','lost','missingWalls',
  'beforeVents','afterVents','axes','angles','OKLab','fields','picks','note','hash']];
 for(const h of houses) h.trials.forEach((t,i)=>{
  const e=t.evidence,v=e.vents;
  rows.push([h.id,i,t.phase,t.label,t.ok,t.s,t.a,t.reason,t.exception,e.lost,e.flow?.missingWalls,
   v?.before,v?.after,v?.axes.map(a=>(a.wall+1)+'@'+a.u),e.angles,t.facts?.delta,t.fields,
   modes.filter(k=>h.picks[k]===i),e.note,t.hash]);
 });
 return rows.map(r=>r.map(x=>String(x??'').replace(/[\r\n\t]/g,' ')||'-').join('\t')).join('\n')+'\n';
}

function present(h) {
 for(const t of h.trials) {
  if(!t.ok) {
   t.reason=[...new Set(t.issues)].join(' ');
   if(t.evidence.note.startsWith('Исключение для applied')) t.evidence.note='После смены крыши исчезнут исходные детали.';
   if(t.evidence.note.startsWith('Отказ вне перечня')) t.evidence.note='Сохраняем предыдущий вариант.';
  }
  const axes=t.evidence.vents?.axes;
  if(axes?.length) t.evidence.note+=' Оси выходов по стенам, в метрах — '+axes.map(x=>(x.wall+1)+' ('+x.u+')').join(', ')+'.';
 }
 return h;
}

function main() {
 assert.deepEqual(list('rows'),ids.map(id=>id+'.json'));
 const houses=ids.map(id=>validate(read(root+'/rows/'+id+'.json'),id));
 const summary=stats(houses);
 const rows=houses.flatMap(h=>h.trials);
 const out={summary,total:rows.length,refused:rows.filter(t=>!t.ok).length,
  partial:houses.filter(h=>selected(h,'tint').s<100).map(h=>h.id),
  series:{'471':stats(houses.slice(0,48)),'481':stats(houses.slice(48))}};
 if(!process.argv.includes('--preview')) {
  const audit=list('audit').flatMap(f=>readFileSync(root+'/audit/'+f,'utf8').trim().split('\n').map(l=>JSON.parse(l)));
  out.replayed=validateAudit(ids,audit);
  save(root+'/results.json',out);
 }
 mkdirSync(root+'/web',{recursive:true});
 writeFileSync(root+'/web/trials.tsv',ledger(houses));
 save(root+'/web/data.json',{summary,houses:houses.map(present)});
 console.log(summary,out.total,out.refused,out.partial);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) main();
