import {readFileSync} from 'node:fs';
import {releaseCheck} from './audit.mjs';

const root=process.argv[2],read=name=>JSON.parse(readFileSync(root+'/'+name+'.json'));
const cards=read('projects'),rules=read('guidelines'),report=read('report');
releaseCheck(cards);
const attempts=report.log.flatMap(r=>r.attempts);
const studies=cards.map(c=>read('houses/'+c.id+'/audit'));
const sum=xs=>xs.reduce((s,n)=>s+n,0);
const counts=xs=>Object.fromEntries(Object.entries(Object.groupBy(xs,x=>x)).map(([k,v])=>[k,v.length]));
const distribution=Object.fromEntries(['plan','floors','material','roof','form','plot','grade','garden','neighbours']
 .map(key=>[key,counts(cards.map(c=>c[key]??'simple'))]));
const sizes=Object.fromEntries(['windows','openings','outlet'].map(k=>[k,sum(cards.map(c=>c[k]))]));
const checks=Object.fromEntries(Object.keys(rules[cards[0].id]).map(id=>{
 const pairs=cards.map(c=>rules[c.id][id]).filter(([,n])=>n);
 return [id,{full:pairs.filter(([a,b])=>a===b).length,eligible:pairs.length,
  cases:sum(pairs.map(([a])=>a)),total:sum(pairs.map(([,b])=>b))}];
}));
const variants=Object.keys(cards[0].comparison).map(key=>{
 const rows=cards.map(({comparison})=>comparison[key]),ok=rows.filter(v=>!v.error);
 return [key,{usable:ok.length,rejected:counts(rows.filter(v=>v.error).map(v=>v.error)),
  openings:sum(ok.map(r=>r.openings)),conflicts:sum(ok.map(r=>r.conflicts.length)),
  homes:ok.filter(r=>r.conflicts.length).length,commonGable:ok.filter(r=>r.commonGable).length,
  shortEaves:counts(ok.map(r=>r.shortEaves)),cut:ok.filter(r=>r.cuts).length}];
});
function change(key){
 const eligible=studies.map(({facade:f})=>[f.control[key],f.selected[key]]).filter(v=>v.every(Number.isFinite));
 return {n:eligible.length,up:eligible.filter(([a,b])=>b>a+1e-8).length,down:eligible.filter(([a,b])=>b<a-1e-8).length};
}
const lights=studies.map(d=>d.facade.selected.floors.flatMap(f=>f.lights));
const delta=Object.fromEntries(['axes','light','privateRays','hits','outlets'].map(k=>[k,change(k)]));
console.log(JSON.stringify({config:report.config,training:report.training,
 ids:cards.map(c=>[c.id,c.seed,c.hash]),distribution,sizes,attempts:attempts.length,
 errors:counts(attempts.filter(a=>a.error).map(a=>a.error)),codes:new Set(cards.flatMap(c=>c.applied)).size,
 noHits:cards.filter(r=>!r.hits.length).length,spaces:sum(cards.flatMap(c=>c.rooms)),
 roomsWithLight:lights.flat().length,neighbourEffect:lights.filter(a=>a.some(p=>p.without-p.lux>1e-6)).length,
 roofChanged:cards.filter(c=>!c.comparison.oldRoof.error&&c.comparison.oldRoof.volume!==c.signature).length,
 openingChange:counts(cards.map(c=>c.changed)),delta,controls:Object.fromEntries(variants),checks},null,2));
