import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdirSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {catalog,freeSeries,hash} from './pool32.mjs';
import {elevation21,generate} from './synth/core.mjs';
import {profiles21} from './synth/styles21.mjs';
import {shapeKey} from './wave32.mjs';

const plans=['bar','bay','court','cut','wing'];
const base=['card','shape','volume','svg'];
const extra=['fine','rough'];
const folds=plans.map((_,i)=>i);
export function fold({plan,style,floors}){
 const k=plans.indexOf(plan);
 assert.ok(k>=0&&[1,2].includes(floors));
 return (k-2*(style-1)-(floors-1)+50)%5;
}

function shared(rows,j,key){
 const held=new Set(rows.filter(r=>r.fold===j).map(r=>r[key]));
 assert.ok(!held.has(undefined));
 return r=>held.has(r[key]);
}

export function partition(rows,j,key){
 const overlap=(key?[...base,key]:base).map(k=>shared(rows,j,k));
 return rows.map(r=>r.fold===j?'B':overlap.some(fn=>fn(r))?'Q':'A');
}

function counts(rows){
 const n=rows.length;
 const byPlan=Object.fromEntries(plans.map(k=>[k,rows.filter(r=>r.plan===k).length]));
 return {n,plans:byPlan,profiles:new Set(rows.map(r=>r.style)).size};
}

function report(rows,j,key){
 const parts=partition(rows,j,key);
 const part=id=>counts(rows.filter((_,i)=>parts[i]===id));
 const A=part('A'),B=part('B'),Q=part('Q');
 assert.ok(A.n&&B.n&&A.n+B.n+Q.n===rows.length);
 const gap=Math.max(...plans.map(k=>Math.abs(A.plans[k]/A.n-B.plans[k]/B.n)));
 return {A,B,Q,gap,missing:plans.filter(k=>!A.plans[k]||!B.plans[k])};
}

function summary(rows,j){
 const held=rows.filter(r=>r.fold===j);
 const rest=rows.filter(r=>r.fold!==j);
 const overlap=key=>{
  const seen=new Set(rest.map(r=>r[key]));
  return held.filter(r=>seen.has(r[key])).length;
 };
 const seen=Object.fromEntries([...base,...extra].map(k=>[k,overlap(k)]));
 return {j,seen,exact:report(rows,j),fine:report(rows,j,'fine'),rough:report(rows,j,'rough')};
}

function series(site,lib,style){
 const {pool,rejected}=freeSeries(site,style);
 const cards=new Map();
 for(const r of [...pool,...rejected]){
  const {plan,floors}=r.project.input;
  const key=plan+'-'+floors;
  const card=r.project.yard.house;
  if(cards.has(key))assert.equal(cards.get(key),card);
  cards.set(key,card);
 }
 assert.equal(cards.size,10);
 return pool.map(({id,signature,project:{input,yard}})=>{
  const {plan,floors}=input;
  const h=generate(lib,structuredClone(input));
  const front=elevation21(h,h.walls[0]).replace(/\sdata-[\w-]+="[^"]*"/g,'');
  const svg=createHash('sha256').update(front).digest('hex');
  const key=n=>hash(shapeKey(h.pts,false,n));
  return {style,id,plan,floors,card:yard.house,fold:fold({style,plan,floors}),
   volume:hash(signature),shape:key(1e6),fine:key(100),rough:key(20),svg};
 });
}

function run(site,out){
 const lib=catalog(site);
 const rows=profiles21.flatMap(({id})=>series(site,lib,id));
 assert.equal(rows.length,1778);
 assert.equal(new Set(rows.map(r=>r.card)).size,240);
 const distinct=Object.fromEntries([...base,...extra].map(k=>[k,new Set(rows.map(r=>r[k])).size]));
 const data={count:rows.length,version:hash(rows),distinct,folds:folds.map(j=>summary(rows,j))};
 mkdirSync(out,{recursive:true});
 writeFileSync(out+'/families.json',JSON.stringify(data)+'\n');
 writeFileSync(out+'/keys.json',JSON.stringify(rows)+'\n');
}
if(import.meta.url===pathToFileURL(process.argv[1]).href)run(...process.argv.slice(2));
