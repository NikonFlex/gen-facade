import assert from 'node:assert/strict';
import {copyFileSync,mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {hash} from './pool32.mjs';
import {profiles21} from './synth/styles21.mjs';
import {groups,dependence,allocate,purge} from './wave32.mjs';

const dir=process.argv[2];
if(!dir)throw Error('node reportWave32.mjs OUT');
const all=profiles21.flatMap(({id})=>JSON.parse(readFileSync(dir+'/audit/'+id+'.json')));
const valid=all.filter(r=>r.accepted);
assert.equal(all.length,2400);assert.equal(valid.length,1778);
const counts=values=>Object.fromEntries(Object.entries(Object.groupBy(values,x=>x)).map(([k,a])=>[k,a.length]));
const count=(rows,predicate)=>rows.filter(predicate).length;
function quantiles(xs){
 const s=xs.filter(Number.isFinite).sort((a,b)=>a-b);
 function at(q){
  if(!s.length)return null;
  const i=(s.length-1)*q,v=s[Math.floor(i)];
  return v+(s[Math.ceil(i)]-v)*(i%1);
 }
 return {n:s.length,p10:at(.1),median:at(.5),p90:at(.9),p95:at(.95)};
}
function stats(rows){
 const metrics=['aspect','heightRatio','level','entry','offset','slope','glassRatio','windowRatio','windows','blank'];
 const categories=['plan','floors','deck','roof','material','theme','colour'];
 return {n:rows.length,noHit:count(rows,r=>!r.hits),complete:count(rows,r=>r.complete),
  replaced:count(rows,r=>r.replaced),wing:count(rows,r=>r.wings),centred:count(rows,r=>r.offset<1e-8),
  ...Object.fromEntries(metrics.map(k=>[k,quantiles(rows.map(r=>r[k]))])),
  ...Object.fromEntries(categories.map(k=>[k,counts(rows.map(r=>r[k]))])),
  details:counts(rows.flatMap(r=>r.applied))};
}

function association(rows,a,b){
 const x=rows.map(r=>r[a]),y=rows.map(r=>r[b]);
 function shuffle(stratify){
  const blocks=Object.values(Object.groupBy(rows.map((_,i)=>i),i=>stratify?rows[i].style:0));
  let seed=854;
  const series=Array.from({length:199},()=>{
   const z=y.slice();
   for(const block of blocks)for(let i=block.length-1;i>0;i--){
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    const j=Math.floor(seed/2**32*(i+1)),u=block[i],v=block[j];
    [z[u],z[v]]=[z[v],z[u]];
   }
   return dependence(x,z);
  });
  const {median,p95}=quantiles(series);
  return {median,p95};
 }
 return {a,b,value:dependence(x,y),shuffle:shuffle(false),within:a==='style'?null:shuffle(true)};
}
const pairs=[['style','material'],['style','roof'],['style','plan'],['style','floors'],
 ['material','theme'],['material','roof'],['floors','deck']];
const admissions=['plan','floors','roof','deck'].map(k=>[k,'accepted']);
const splitKey=i=>parseInt(hash(i).slice(0,2),16)<51;
function leakage(keys){
 const ids=groups(valid.map(r=>keys.map(k=>r[k])));
 const sizes=Object.values(counts(ids));
 function split(assignment){
  const first=new Set(ids.filter((_,i)=>!assignment[i]));
  const held=ids.filter((_,i)=>assignment[i]);
  return {n:held.length,seen:held.filter(id=>first.has(id)).length,
   profiles:new Set(valid.filter((_,i)=>assignment[i]).map(r=>r.style)).size};
 }
 const grouped=split(ids.map(splitKey));
 assert.equal(grouped.seen,0);
 return {keys,groups:sizes.length,largest:Math.max(...sizes),singletons:sizes.filter(n=>n===1).length,
  individual:split(ids.map((_,i)=>splitKey(i))),grouped};
}
const components=groups(valid.map(r=>[r.volume,r.card,r.shape]));
const second=allocate(components,valid.map(r=>r.style));
const train=new Set(components.filter((_,i)=>!second[i]));
assert.ok(components.every((id,i)=>!second[i]||!train.has(id)));
const distribution=profiles21.map(p=>{
 const n=count(valid,r=>r.style===p.id);
 const held=count(valid,(r,i)=>second[i]&&r.style===p.id);
 assert.ok(held<n);
 return {profile:p.id,n,held};
});
const recipes=Object.values(Object.groupBy(all,r=>r.style+'-'+r.floors));
const heldCards=new Set(recipes.map(rs=>{
 const cards=[...new Set(rs.map(r=>r.card))];
 assert.equal(cards.length,5);
 return cards.sort((a,b)=>hash(a).localeCompare(hash(b)))[0];
}));
assert.equal(heldCards.size,48);
const partition=purge(valid,heldCards);
function composition(assign){
 const parts=Object.groupBy(valid,(_,i)=>assign[i]);
 for(const key of ['volume','shape','card']){
  const a=new Set(parts.A.map(r=>r[key]));
  assert.ok(parts.B.every(r=>!a.has(r[key])));
 }
 return Object.fromEntries(Object.entries(parts).map(([k,rs])=>[k,{
  n:rs.length,plans:counts(rs.map(r=>r.plan)),floors:counts(rs.map(r=>r.floors)),
  profiles:counts(rs.map(r=>r.style)),cards:new Set(rs.map(r=>r.card)).size
 }]));
}
const audit={distribution,greedy:composition(second.map(b=>b?'B':'A')),purged:composition(partition),version:hash(all),attempts:all.length,summary:stats(valid),
 rejected:counts(all.filter(r=>!r.accepted).map(r=>r.reason)),
 profiles:profiles21.map(({id,label})=>({id,label,...stats(valid.filter(r=>r.style===id))})),
 slopeByRoof:Object.fromEntries(Object.entries(Object.groupBy(valid,r=>r.roof))
  .map(([k,rs])=>[k,quantiles(rs.map(r=>r.slope))])),
 associations:{all:[...pairs,...admissions].map(([a,b])=>association(all,a,b)),
  valid:pairs.map(([a,b])=>association(valid,a,b))},
 splits:[['volume'],['card'],['shape'],['coarse'],['volume','card'],['volume','card','shape'],
  ['volume','card','coarse']].map(leakage)};
mkdirSync(dir+'/site',{recursive:true});
writeFileSync(dir+'/site/audit.json',JSON.stringify(audit)+'\n');
valid.forEach((r,i)=>{
 r.component=components[i];
 r.purged=partition[i];
 r.partition=second[i]?'B':'A';
});
const fields=[...new Set(all.flatMap(Object.keys))];
const escape=x=>typeof x==='string'?'"'+x.replaceAll('"','""')+'"':Array.isArray(x)?x.join(' '):x;
const rows=all.map(r=>fields.map(k=>escape(r[k])).join(','));
writeFileSync(dir+'/site/houses.csv',[fields.join(','),...rows].join('\n')+'\n');
copyFileSync(new URL('wave32.html',import.meta.url),dir+'/site/index.html');
