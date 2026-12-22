import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readdirSync,readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {root} from './render.mjs';
import {metric} from './report.mjs';

const read=file=>JSON.parse(readFileSync(root+file));
const moves=['one10','axis10','balanced','row','wall'];
const clean=v=>v.vertical===0&&v.mirror===0&&!v.other.length;

export function select(rows,key){
 for(const name of moves){
  const row=rows.find(r=>r.name===name);
  if(row&&clean(row[key]))return row;
 }
 return null;
}

function simulate(rows){
 const groups=Object.values(Object.groupBy(rows.filter(r=>r.truth.links.length),r=>r.key.slice(0,2).join()));
 const eligible=groups.filter(g=>g.some(r=>r.name==='one10'));
 const decisions=eligible.map(g=>{
  const exact=select(g,'truth');
  const results={};
  for(const key of ['net','template']){
   const pick=select(g,key);
   results[key]={pick:pick?.name??null,miss:!!exact&&!pick,falsePass:!!pick&&!clean(pick.truth)};
  }
  return {key:g[0].key.slice(0,2),exact:exact?.name??null,...results};
 });
 const summary={linked:groups.length,eligible:eligible.length,possible:decisions.filter(d=>d.exact).length};
 for(const key of ['exact','net','template']){
  const choices=decisions.map(d=>key==='exact'?d.exact:d[key].pick);
  const counts=Object.fromEntries([null,...moves].map(n=>[n,choices.filter(v=>v===n).length]));
  summary[key]={counts,miss:decisions.filter(d=>d[key]?.miss).length,falsePass:decisions.filter(d=>d[key]?.falsePass).length};
 }
 return {summary,decisions};
}

function pairs(split,seen=new Set()){
 const images=new Set();
 let overlap=0,n=0;
 for(const file of readdirSync(root+split).filter(f=>f.endsWith('.json'))){
  for(const s of read(split+'/'+file).samples)for(const r of s.rows)if(!r.skip){
   const key=createHash('sha256').update(s.source+'|'+r.image).digest('hex');
   images.add(key);n++;
   if(seen.has(key))overlap++;
   if(split!=='hold'||!s.rows.some(v=>v.name==='axis10')||!moves.includes(r.name))continue;
   const i=r.truth.links[0][0];
   assert.ok(Math.abs(r.after[i].u-s.before[i].u-.10)<1e-6);
  }
 }
 return {images,n,unique:images.size,overlap};
}

function subset(rows){
 const stats={n:rows.length,houses:new Set(rows.map(r=>r.key[0])).size};
 for(const m of ['net','template']){
  stats[m]={exact:rows.filter(r=>r[m].exact).length,vertical:metric(rows,m,'vertical'),mirror:metric(rows,m,'mirror')};
 }
 return stats;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const seen=new Set([...pairs('train').images,...pairs('dev').images]);
 const counts={};
 for(const split of ['hold','replay']){
  const {n,unique,overlap}=pairs(split,seen);
  counts[split]={n,unique,overlap};
 }
 const rows=read('hold-cases.json');
 const result={counts,novel:subset(rows.filter(r=>r.key[0]!=='521-h47')),simulation:simulate(rows)};
 writeFileSync(root+'diagnostics.json',JSON.stringify(result,null,2));
}
