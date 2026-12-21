import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {catalog,freePool,hash} from './pool32.mjs';
import {rank31} from './synth/rank31.mjs';
import {profiles21} from './synth/styles21.mjs';
import {overlapDistance,selectShape} from './wave32.mjs';
import {compareShapes} from './compare31/build.mjs';

const [site,dir]=process.argv.slice(2);
if(!dir)throw Error('node selectWave32.mjs SITE31 OUT');
const lib=catalog(site);
const old=new Set(profiles21.flatMap(p=>freePool(site,p.id).map(r=>r.signature)));
const mean=xs=>xs.length?xs.reduce((a,b)=>a+b,0)/xs.length:null;
const names=['score','mmr','silhouette'];
function describe({rows,missing},base){
 const ids=rows.map(r=>r.id);
 assert.equal(rows.length,new Set(rows.map(r=>r.signature)).size);
 const distances=rows.flatMap((r,i)=>rows.slice(0,i).map(s=>overlapDistance(r.top,s.top)));
 assert.ok(distances.every(d=>d>=-1e-8&&d<=1+1e-8));
 const count=k=>new Set(rows.map(r=>r.project.input[k])).size;
 return {ids,missing,distance:mean(distances),score:mean(rows.map(r=>r.score)),plans:count('plan'),
  roofs:count('roof'),materials:count('material'),hits:mean(rows.map(r=>Number(r.hits.length>0))),
  overlap:ids.filter(i=>base.rows.some(r=>r.id===i)).length};
}
const rows=[],trials=[];
let cards;
for(const {id:style,label} of profiles21){
 const data=JSON.parse(readFileSync(dir+'/new/'+style+'.json'));
 const {pool,rejected,options}=data;
 cards??=data.cards;
 assert.equal(cards,data.cards);
 assert.deepEqual(options,{style,mode:'free',seed:32100,budget:50});
 assert.deepEqual([...pool,...rejected].map(r=>r.id).sort((a,b)=>a-b),Array.from({length:50},(_,i)=>i));
 const available=pool.filter(r=>!old.has(r.signature)).map(r=>({...r,top:JSON.parse(r.signature).at(-1)[0]}));
 const picks={score:rank31(available,'score'),mmr:rank31(available,'mmr'),silhouette:selectShape(available)};
 const methods=Object.fromEntries(names.map(k=>[k,describe(picks[k],picks.score)]));
 rows.push({style,label,hash:hash(data),accepted:pool.length,repeat:pool.length-available.length,...methods});
 if(names.every(k=>!picks[k].missing)){
  trials.push({style,label,methods:Object.fromEntries(names.map(k=>[k,picks[k].rows.map(r=>r.project)]))});
 }
}
const complete=rows.filter(r=>names.every(k=>!r[k].missing));
function aggregate(k){
 const report={};
 for(const field of ['distance','score','plans','roofs','materials','hits','overlap']){
  const values=complete.map(r=>r[k][field]),delta=complete.map(r=>r[k][field]-r.score[field]);
  report[field]={mean:mean(values),up:delta.filter(x=>x>1e-9).length,down:delta.filter(x=>x< -1e-9).length};
 }
 return report;
}
const summary={cards,complete:complete.length,accepted:rows.reduce((s,r)=>s+r.accepted,0),
 repeats:rows.reduce((s,r)=>s+r.repeat,0),...Object.fromEntries(names.map(k=>[k,aggregate(k)]))};
mkdirSync(dir+'/site',{recursive:true});
writeFileSync(dir+'/site/selection.json',JSON.stringify({summary,rows})+'\n');
console.log(JSON.stringify(summary));
if(trials.length)compareShapes(dir+'/site/compare',lib,trials);
