import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {score} from '../gf82/choice.mjs';
import {jobs,route,pick,preserve} from '../gf85/policy.mjs';
import {explain,scales} from '../gf85/report.mjs';
import {decide,intent} from './policy.mjs';

const root='outputs/gf86/';
const load=path=>JSON.parse(readFileSync(path+'.json'));
const read=name=>load(root+name);
const old=name=>load('outputs/gf85/'+name);
const write=(name,data)=>writeFileSync(root+name+'.json',JSON.stringify(data)+'\n');
const ids=Array.from({length:30},(_,i)=>'h'+String(i+1).padStart(2,'0'));
const count=(rows,p)=>rows.filter(p).length;
const avg=(rows,f)=>+(rows.reduce((s,r)=>s+f(r),0)/rows.length).toFixed(4);
const full=x=>x.s>=100-1e-6;
const parts=(row,g,base)=>score(jobs[g],row,base.signals).parts.map(p=>p.points);
const sum=xs=>xs.reduce((a,b)=>a+b,0);

export function summarize(records,method) {
 const rows=records.map(r=>r.runs[method]);
 return {n:rows.length,correct:count(rows,x=>x.correct),s:avg(rows,x=>x.s),a:avg(rows,x=>x.a),
  full:count(rows,full),all:count(rows,x=>full(x)&&x.a>=100-1e-6),issues:count(rows,x=>x.added.length),
  protected:count(rows,x=>x.pick!==x.unprotected)};
}

export function compare(records,before,after) {
 const pairs=records.map(r=>[r.runs[before],r.runs[after]]);
 return {wins:count(pairs,([a,b])=>b.s>a.s+1e-6),losses:count(pairs,([a,b])=>a.s>b.s+1e-6),
  lostParts:count(pairs,([a,b])=>a.actual.some((p,i)=>p>b.actual[i]+1e-6)),
  fixed:count(pairs,([a,b])=>!a.correct&&b.correct),spoiled:count(pairs,([a,b])=>a.correct&&!b.correct),
  changed:count(pairs,([a,b])=>a.hash!==b.hash)};
}

function details(reason) {
 if(reason==='Проём пересекает перекрытие или карниз')return [{
  id:'head',label:'Недостаточно места над окном',why:reason,next:'Уменьшить подъём верха окна.'}];
 return explain(reason);
}

function house(id) {
 const data=old('rows/'+id),extra=read('rows/'+id);
 assert.equal(data.id,id);
 assert.equal(extra.id,id);
 data.groups.forEach((xs,g)=>{
  xs.push(...extra.groups[g]);
  for(const x of xs) {
   if(x.ok) {
    x.points=parts(x,g,xs[0]);
    assert.ok(Math.abs(x.s-sum(x.points))<1e-6);
   } else {
    x.issues=details(x.reason);
    assert.ok(x.issues.length&&x.issues.every(i=>i.id!=='unknown'),x.reason);
   }
  }
 });
 return data;
}

function evaluate(groups,run,target) {
 const {g,pick:index,steps}=run;
 assert.equal(new Set(steps.map(s=>s.join('/'))).size,4);
 assert.ok(!index||steps.some(([a,b])=>g===a&&index===b));
 const row=groups[g][index],base=groups[g][0];
 assert.ok(row.ok);
 const actual=parts(row,target,base);
 const added=row.rules.flatMap((x,k)=>x.pass===false&&base.rules[k].pass!==false?[x.label]:[]);
 return {...run,correct:g===target,actual,s:sum(actual),a:row.a,hash:row.hash,added};
}

function decisions(job,groups,choices) {
 const {first,review}=choices;
 const checked=intent(job.text,review);
 const simple=route(job.text);
 const direct=intent(job.text,simple);
 return {
  locked:decide(groups,first,first.g,false),
  expert:decide(groups,first,review,false),
  checked:decide(groups,first,checked,false),
  expanded:decide(groups,first,checked,true),
  dictionary:decide(groups,null,simple,false),
  deterministic:decide(groups,null,direct,true),
  neuralExpanded:decide(groups,first,review,true)
 };
}

function record(job,data,choices,target) {
 const groups=data.groups;
 const raw=decisions(job,groups,choices);
 const runs=Object.fromEntries(Object.entries(raw).map(([m,r])=>[m,evaluate(groups,r,target)]));
 const rows=groups[target];
 const all=rows.map((_,i)=>i).slice(1);
 const original=all.slice(0,[6,5,6][target]);
 const best=pick(rows,all);
 return {...job,target,runs,baseS:rows[0].s,old:rows[pick(rows,original)].s,ceiling:rows[best].s,
  protectedPick:preserve(rows,all),scales:scales(rows,all)};
}

function results(records) {
 const methods=Object.keys(records[0].runs);
 const transitions=[['locked','expert'],['expert','checked'],['checked','expanded'],
  ['expert','neuralExpanded'],['dictionary','deterministic'],['deterministic','expanded']];
 const group=rows=>Object.fromEntries(methods.map(m=>[m,summarize(rows,m)]));
 const ceiling=key=>({s:avg(records,r=>r[key]),full:count(records,r=>r[key]>=100-1e-6)});
 return {methods:group(records),byGroup:jobs.map((_,i)=>group(records.filter(r=>r.target===i))),
  changes:Object.fromEntries(transitions.map(([a,b])=>[a+'-'+b,compare(records,a,b)])),
  old:ceiling('old'),ceiling:ceiling('ceiling'),baseS:avg(records,r=>r.baseS)};
}

function datasets(houses) {
 const [one,two,three]=[1,2,3].map(i=>read('q'+i));
 const [a,b]=[1,2].map(i=>old('round'+i));
 const gold=old('gold');
 const lines=readFileSync('docs/hybrid/gf86/new.tsv','utf8').trim().split('\n').slice(1);
 const fresh=lines.map(line=>{
  const [house,family,text]=line.split('\t');
  const id='n'+house.slice(1);
  gold[id]=Number(family);
  return {house,id,text};
 });
 return [old('jobs'),fresh].map((set,idx)=>set.map(job=>{
  const id=job.id;
  const first={g:(idx?one[id]:a[id+'-team']).pick-1,idx:(idx?two[id]:b[id+'-team']).pick};
  return record(job,houses[job.house],{first,review:three[id].pick-1},gold[id]-1);
 }));
}

function tables(houses,records) {
 const trials=['house\tgroup\tindex\tlabel\tstatus\tS\tA\thash'];
 const rows=['id\thouse\tgoal\tmethod\tgroup\tsteps\tchosen\tS\tA\tnewIssues\thash'];
 for(const h of Object.values(houses))h.groups.forEach((xs,g)=>xs.slice(1).forEach((x,i)=>{
  trials.push([h.id,jobs[g],i+1,x.label,x.reason??'ok',x.s??'-',x.a??'-',x.hash??'-'].join('\t'));
 }));
 for(const r of records)for(const [m,x] of Object.entries(r.runs)) {
  const steps=x.steps.map(([g,i])=>jobs[g]+'/'+i).join(',');
  rows.push([r.id,r.house,jobs[r.target],m,jobs[x.g],steps,x.pick,x.s,x.a,x.added.join(', '),x.hash].join('\t'));
 }
 for(const [name,lines] of Object.entries({trials,decisions:rows}))
  writeFileSync(root+name+'.tsv',lines.join('\n')+'\n');
}

function main() {
 const houses=Object.fromEntries(ids.map(id=>[id,house(id)]));
 const [records,fresh]=datasets(houses);
 assert.equal(records.length,90);
 assert.equal(new Set(records.map(x=>x.house+'/'+x.target)).size,90);
 assert.equal(new Set(fresh.map(x=>x.house)).size,30);
 const stats=results(records),extra=results(fresh);
 const added=ids.flatMap(id=>read('rows/'+id).groups.flat());
 const rejected=added.filter(x=>!x.ok);
 const reasons={};
 for(const t of rejected)for(const x of details(t.reason))reasons[x.id]=(reasons[x.id]??0)+1;
 write('results',{main:stats,fresh:extra,added:added.length,refused:rejected.length,reasons});
 tables(houses,[...records,...fresh]);
 mkdirSync(root+'web',{recursive:true});
 write('web/data',{houses,records,results:stats,fresh,extra});
 console.log(stats.methods,extra.methods);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
