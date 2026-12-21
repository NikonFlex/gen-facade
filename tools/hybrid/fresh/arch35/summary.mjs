import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {connected} from '../arch34/connected.mjs';
import {releaseCheck} from './series.mjs';

const site=process.argv[2],read=name=>JSON.parse(readFileSync(site+'/'+name+'.json'));
const cards=read('projects'),{log,past,training}=read('report');
releaseCheck(cards.map(r=>({...r,plan:r.outline})));
const count=xs=>Object.fromEntries(Object.entries(Object.groupBy(xs,x=>x)).map(([k,a])=>[k,a.length]));
const sum=xs=>xs.reduce((a,b)=>a+b,0);
const checks=cards.map(({id,alternate,signature,garage},i)=>{
 const take=name=>read('houses/'+id+'/'+name);
 const {floors}=take('plan'),{geometry:h}=take('observed'),audit=take('audit');
 assert.ok(!past.includes(signature));
 assert.equal(log[i].seed,cards[i].seed);
 assert.equal(garage!==null,h.c.seed%4===0);
 const entry=[h.walls[0].openings.find(o=>o.kind==='entry').u,0];
 for(const f of floors){
  const graph=connected(f,entry);
  const names=new Map(f.rooms.map(r=>[r.id,r.name]));
  const direct=graph.some(pair=>pair.some(id=>names.get(id)==='Гостиная')&&pair.some(id=>names.get(id)==='Кухня'));
  assert.equal(direct,f.floor===1&&alternate);
 }
 return audit;
});
const vectors=['outline','floors','scheme','roof','material','plot','garden','grade','neighbours','extraExit'];
const distribution=Object.fromEntries(vectors.map(k=>[k,count(cards.map(c=>c[k]))]));
const sumField=key=>sum(cards.map(c=>c[key]));
const controls=Object.fromEntries(Object.keys(cards[0].comparison).map(key=>{
 const rows=cards.map(c=>c.comparison[key]),ok=rows.filter(v=>!v.error);
 return [key,{usable:ok.length,rejected:count(rows.filter(v=>v.error).map(v=>v.error)),
  openings:sum(ok.map(r=>r.openings)),conflicts:sum(ok.map(r=>r.conflicts.length)),
  homes:ok.filter(r=>r.conflicts.length).length,layoutChanges:rows.filter((r,i)=>!r.error&&r.layout!==cards[i].comparison.final.layout).length,
  volumeChanges:rows.filter((r,i)=>!r.error&&r.volume!==cards[i].signature).length}];
}));
const studies=checks.map(a=>a.facade);
function delta(metric,base='previous'){
 const get=r=>r.composition35?.[metric]??r[metric];
 const pairs=studies.map(s=>[get(s[base]),get(s.selected)]).filter(a=>a.every(Number.isFinite));
 return {n:pairs.length,up:pairs.filter(([a,b])=>b>a+1e-8).length,down:pairs.filter(([a,b])=>b<a-1e-8).length};
}
const metrics=['failRate','mirror','axes','light','privateRays','outlets','hits'];
function checksFor(key){
 return Object.fromEntries(['corner','pier','aspect','aligned','rhythm'].map(k=>{
  const pairs=studies.map(s=>s[key].composition35[k]);
  return [k,[0,1].map(i=>sum(pairs.map(p=>p[i])))];
 }));
}
const attempts=log.flatMap(l=>l.attempts);
const pool=log.map(l=>l.attempts.filter(a=>a.evidence));
const spread=get=>pool.filter(a=>new Set(a.map(r=>get(r.evidence))).size>1).length;
const style={candidates:count(pool.map(p=>p.length)),spread:{material:spread(s=>s.material),roof:spread(s=>s.roof),
 details:spread(s=>s.house.length),score:spread(s=>s.matches+'-'+s.house.length)},
 changed:log.filter(l=>l.seed!==l.control).length};
for(const key of ['control','seed']){
 const chosen=log.map(l=>l.attempts.find(a=>a.seed===l[key]).evidence);
 style[key]={material:chosen.filter(s=>s.material).length,roof:chosen.filter(s=>s.roof).length,
  details:sum(chosen.map(s=>s.house.length)),noHits:chosen.filter(s=>!s.house.length).length};
}
// Exploratory countercheck against the previous winner instead of the baseline.
const improvements=studies.map(({previous:p,candidates})=>{
 const better=candidates.filter(r=>!r.blocked.length&&r.composition35.failRate<p.composition35.failRate-1e-8);
 const protectedRows=better.filter(r=>r.light>=p.light&&r.privateRays<=p.privateRays&&
  (p.axes===null||r.axes!==null&&r.axes>=p.axes));
 return {better:better.length,protected:protectedRows.length};
});
const postHoc={improved:improvements.filter(r=>r.better).length,protected:improvements.filter(r=>r.protected).length};
const facade={postHoc,changed:cards.filter(r=>r.changed).length,previous:checksFor('previous'),selected:checksFor('selected'),
 delta:Object.fromEntries(metrics.map(k=>[k,delta(k)])),
 protected:Object.fromEntries(['light','axes','privateRays'].map(k=>[k,delta(k,'control')]))};
console.log(JSON.stringify({training,houses:cards.length,attempts:attempts.length,errors:count(attempts.filter(a=>a.error).map(a=>a.error)),
 distribution,garage:cards.filter(c=>c.garage).length,openings:sumField('openings'),windows:sumField('windows'),
 spaces:sum(cards.flatMap(c=>c.rooms)),codes:new Set(cards.flatMap(c=>c.applied)).size,applications:sum(cards.map(c=>c.applied.length)),
 controls,style,facade,ids:cards.map(c=>[c.id,c.seed,c.hash])},null,2));
