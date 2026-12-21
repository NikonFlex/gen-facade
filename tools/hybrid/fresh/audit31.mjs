import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {proposals31} from './synth/proposals31.mjs';
import {link25,restore25} from './synth/project25.mjs';
import {methods31,rank31,protocol31,exhibit31} from './synth/rank31.mjs';
import {profiles21} from './synth/styles21.mjs';

const [catalog,series,out]=process.argv.slice(2);
const read=file=>JSON.parse(readFileSync(file));
const lib={...read(catalog),houses:read(series).cards};
const report=read(out+'/report.json'),gallery=read(out+'/gallery/projects.json');
const experiment=read(out+'/experiment.json');
const used=new Set();
const total=list=>list.reduce((a,b)=>a+b,0);

function verifyPool(data,summary){
 const {options,base,pool,rejected}=data;
 const attempts=[...pool,...rejected].sort((a,b)=>a.id-b.id);
 const expected=proposals31(lib,base,options);
 assert.equal(attempts.length,protocol31.budget);
 for(const [id,row] of attempts.entries()){
  assert.equal(row.id,id);
  assert.equal(link25(row.project),link25(expected[id]));
  assert.ok(row.reason||Number.isFinite(row.score));
 }
 assert.equal(pool.length,summary.accepted);
 for(const key of methods31){
  const {rows,missing}=rank31(pool,key,options);
  assert.deepEqual(rows.map(row=>row.id),summary[key].ids);
  assert.equal(missing,summary[key].missing);
  if(options.mode==='free'){
   const entry=experiment.find(e=>e.style===options.style);
   assert.deepEqual(rows.map(row=>row.project),entry.methods[key]);
  }
 }
 if(base)for(const row of pool)assert.deepEqual(row.project.input.fixed,base.input.fixed);
}

function checkGallery(pool,style){
 const cards=gallery.filter(row=>row.style===style);
 assert.equal(cards.length,protocol31.count);
 const {rows}=exhibit31(pool.filter(r=>!used.has(r.signature)));
 for(const [i,card] of cards.entries()){
  const project=restore25(lib.houses,card.href.slice(3));
  assert.equal(link25(project),link25(rows[i].project));
  used.add(rows[i].signature);
 }
}

for(const mode of ['free','fixed']){
 const subset=report.filter(s=>s.mode===mode);
 assert.equal(new Set(subset.map(s=>s.style)).size,profiles21.length);
 let constant=0,zeros=0;
 for(const summary of subset){
  const data=read(out+'/pools/'+mode+'-'+summary.style+'.json');
  verifyPool(data,summary);
  if(mode==='free')checkGallery(data.pool,summary.style);
  if(new Set(data.pool.map(r=>r.rules)).size===1)constant++;
  if(!data.pool.some(r=>r.rules>0))zeros++;
 }
 console.log(mode,'accepted',total(subset.map(s=>s.accepted)),'constant',constant,'zero',zeros);
 for(const key of methods31){
  const sums=['missing','plans','roofs','drained','windows'].map(field=>total(subset.map(s=>s[key][field])));
  console.log(key,...sums);
 }
}
assert.equal(used.size,gallery.length);
console.log('gallery',used.size,'outlets',total(gallery.map(r=>r.outlets)));
