import assert from 'node:assert/strict';
import {mkdirSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {catalog,freeSeries,hash} from './pool32.mjs';
import {generate,roofTriangles} from './synth/core.mjs';
import {check31} from './synth/check31.mjs';
import {profiles21} from './synth/styles21.mjs';
import {angle,shapeKey} from './wave32.mjs';

const [site,three,out,first='1',last='24']=process.argv.slice(2);
if(!out)throw Error('node auditWave32.mjs SITE31 THREE OUT [FIRST LAST]');
const T=await import(resolve(three,'three.module.js')),lib=catalog(site);
function measure(r,style){
 const h=generate(lib,structuredClone(r.project.input)),audit=check31(h);
 for(const key of Object.keys(audit))assert.deepEqual(audit[key],r[key]);
 const w=h.walls[0],entry=w.openings.find(o=>o.kind==='entry').u/w.length;
 const {width,depth,level}=h.c;
 const {glassRatio,windowRatio,blank}=h.metrics;
 assert.ok(glassRatio>=0&&glassRatio<=windowRatio&&windowRatio<=1);
 assert.ok(entry>0&&entry<1);
 const replaced=h.decor.parts.some(p=>p.cut&&h.walls[p.wall].openings[p.opening]?.kind==='window');
 const target=profiles21.find(x=>x.id===style).items;
 const hits=target.filter(id=>audit.applied.includes(id));
 assert.equal(hits.length,r.hits.length);
 const slope=angle(roofTriangles(h,T));
 assert.ok(slope===null||Number.isFinite(slope));
 return {volume:hash(r.signature),shape:hash(shapeKey(h.pts)),coarse:hash(shapeKey(h.pts,true)),
  aspect:width/depth,heightRatio:level*h.c.floors/width,entry,offset:Math.abs(.5-entry),level,
  wings:h.blocks.length,slope,glassRatio,windowRatio,blank,windows:audit.windows,replaced,
  colour:h.colors.main,hits:hits.length,complete:hits.length===target.length,applied:audit.applied};
}
mkdirSync(out,{recursive:true});
for(let style=Number(first);style<=Number(last);style++){
 const {pool,rejected}=freeSeries(site,style);
 const all=[...pool,...rejected].sort((a,b)=>a.id-b.id);
 assert.deepEqual(all.map(r=>r.id),Array.from({length:100},(_,i)=>i));
 const rows=all.map(r=>{
  const {plan,floors,roof,deck,material,theme}=r.project.input;
  const accepted=!Object.hasOwn(r,'reason');
  return {style,id:r.id,card:r.project.yard.house,plan,floors,roof,deck,material,theme,accepted,
   ...(accepted?measure(r,style):{reason:r.reason})};
 });
 writeFileSync(out+'/'+style+'.json',JSON.stringify(rows)+'\n');
 console.log(style,pool.length);
}
