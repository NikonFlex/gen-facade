import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const fromRoot=path=>pathToFileURL(resolve(path));
const moduleRoot='tools/hybrid/fresh/synth/';
const {catalog21}=await import(fromRoot(moduleRoot+'registry21.mjs'));
const {profiles21}=await import(fromRoot(moduleRoot+'styles21.mjs'));
const local=file=>new URL(file,import.meta.url);
const table=file=>readFileSync(file,'utf8').trimEnd().split(/\r?\n/);
function index(path){
 const [head,...lines]=table(path);
 const keys=head.split('\t');
 const rows=new Map();
 for(const values of lines.map(line=>line.split('\t'))){
  assert.equal(values.length,keys.length,path);
  assert(!rows.has(values[0]),'Duplicate key '+values[0]);
  rows.set(values[0],Object.fromEntries(keys.map((k,i)=>[k,values[i]])));
 }
 return rows;
}
function recommendations(){
 const rows=new Map();
 for(const line of table(local('display.txt'))){
  const [range,role,purpose,related,review]=line.split('|');
  const [first,last=first]=range.split('-').map(Number);
  for(let id=first;id<=last;id++){
   assert(!rows.has(id),'Duplicate review '+id);
   rows.set(id,{role,purpose,related,review});
  }
 }
 assert.equal(rows.size,183);
 return rows;
}
const docs=file=>index('docs/hybrid/gf21/'+file+'.tsv');
const status=docs('status'),map=docs('inventory-map'),rules=docs('evidence-questions');
const styles=docs('styles'),academic=docs('style-literature'),advice=recommendations();
const direct=index('docs/hybrid/gf22/literature/directions.tsv');
const numbers=t=>t.split(',').map(Number);
const list=ids=>ids.length?ids.join(','):'-';
function usage(id){
 const profiles=[],confirmed=[];
 for(const p of profiles21){
  const key=String(p.id),academicRow=academic.get(key);
  assert.deepEqual(numbers(academicRow.items),p.items);
  const known=numbers(academicRow.item_support.match(/^\+([\d,]+)/)?.[1]??'');
  assert.equal(known.includes(id),numbers(direct.get(key)?.direct??'').includes(id));
  assert.equal(styles.get(String(id))[key]==='E',p.items.includes(id));
  if(p.items.includes(id))profiles.push(p.id);
  if(known.includes(id))confirmed.push(p.id);
 }
 return {profiles:list(profiles),direct:list(confirmed)};
}
export function inventory(){
 return catalog21.map(([id,family,priority,name])=>{
  const key=String(id),s=status.get(key),m=map.get(key),sty=styles.get(key);
  const {basis,question,module,limitation}=s;
  assert.equal(name,s.name);assert.equal(name,m.name);assert.equal(name,sty.label);
  assert.equal(priority,s.priority);assert.equal(question,m.question);assert.equal(basis,m.basis);
  assert(existsSync(moduleRoot+module));
  return {id,name,priority,family,module,basis,source:m.source,question,
   placement:rules.get(question).condition,reject:sty.G,limitation,...usage(id),...advice.get(id)};
 });
}
export function check(rows){
 assert.equal(rows.length,183);
 assert.deepEqual(rows.map(r=>r.id),Array.from({length:183},(_,i)=>i+1));
 const reference=inventory();
 for(const row of rows){
  assert.deepEqual(row,reference[row.id-1]);
  assert(row.placement&&row.review&&row.purpose&&row.role&&row.reject);
  if(row.related==='-')continue;
  const ids=numbers(row.related);
  assert.equal(new Set(ids).size,ids.length);
  for(const n of ids)assert(n!==row.id&&rows[n-1]?.id===n);
 }
}
export function serialize(rows){
 check(rows);
 return [Object.keys(rows[0]),...rows.map(r=>Object.values(r))].map(values=>values.join('\t')).join('\n')+'\n';
}
export function assemblies(log,ids){
 const walls=new Map(),complete=[],partial=[];
 for(const r of log){
  if(r.status!=='applied'||!ids.includes(r.id))continue;
  if(!walls.has(r.wall))walls.set(r.wall,new Set());
  walls.get(r.wall).add(r.id);
 }
 for(const [w,set] of walls)(set.size===ids.length?complete:partial).push(w);
 return {complete,partial};
}
const values=(p,k)=>p.points.map(v=>v[k]);
const low=p=>Math.min(...values(p,1)),high=p=>Math.max(...values(p,1));
const axis=p=>(Math.min(...values(p,0))+Math.max(...values(p,0)))/2;
const same=(a,b)=>Math.abs(a-b)<1e-7;
export function capFits(parts,wall){
 const selected=id=>parts.filter(p=>p.wall===wall&&p.id===id);
 const shafts=selected(114),caps=selected(115);
 if(!shafts.length||!caps.length)return false;
 const a=shafts.filter(p=>same(high(p),Math.max(...shafts.map(high))));
 const b=caps.filter(p=>same(low(p),Math.min(...caps.map(low))));
 return a.length===1&&b.length===1&&same(axis(a[0]),axis(b[0]))&&same(high(a[0]),low(b[0]))&&
  Math.min(a[0].z+a[0].depth,b[0].z+b[0].depth)>Math.max(a[0].z,b[0].z);
}
const [entry,destination]=process.argv.slice(1);
if(entry&&fromRoot(entry).href===import.meta.url){
 const text=serialize(inventory());
 if(destination)writeFileSync(destination,text);
 else process.stdout.write(text);
}
