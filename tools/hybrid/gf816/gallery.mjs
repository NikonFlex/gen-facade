import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {generate} from '../fresh/synth/core.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {raster} from '../gf815/eyes.mjs';
import {reconstruct} from './frames.mjs';
import {detail} from './limits.mjs';
import {root} from './scan.mjs';

function example(diagnosis){
 const id='531-h29';
 const doc=read(root+'diagnosis/'+id+'.json');
 const item=diagnosis.deficits.find(x=>x.id===id&&x.target===10);
 assert(item.full);
 const a=doc.actions.find(o=>o.code===item.best.pick);
 const p=read('outputs/gf815/series/source/houses/h29/project.json');
 const source=generate(lib,structuredClone(p.input)),after=generate(lib,reconstruct(p,a).input);
 const w=4,box=[40+Math.ceil(source.walls[w].length*40),40+Math.ceil(source.c.level*source.c.floors*40)];
 const changes=doc.nodes.flatMap(o=>{
  const [u,b,t,width]=a.x.coords[o.wall][o.index];
  if(o.u===u&&o.b===b&&o.t===t&&o.width===width)return [];
  assert(o.width===width&&o.u===u&&Math.abs(b-o.b-.1)<1e-6&&Math.abs(t-o.t-.1)<1e-6);
  return [o.wall];
 });
 assert(changes.includes(w));
 return {left:raster(source,w,box),right:raster(after,w,box),count:changes.length,
  lux:doc.base.lux,after:a.result.lux,gain:item.best.gain,...diagnosis.summary};
}

function action(doc,a){
 const changed=[],walls=new Set();
 for(const o of doc.nodes){
  const [u,b,t,width]=a.x.coords[o.wall][o.index];
  const d=[u-o.u,b-o.b,t-o.t,width-o.width].map(v=>+(v*100).toFixed(3));
  if(!d.some(Boolean))continue;
  changed.push(d);
  walls.add(o.wall);
 }
 const {garden,lux}=a.result;
 return {changed,walls:[...walls],reason:detail(a.result),garden,lux,outside:a.outside};
}

const jobs=read(root+'jobs.json'),report=read(root+'results.json'),sight=read(root+'sight.json');
const houses={};
for(const id of new Set(jobs.map(j=>j.id))){
 const d=read(root+'test/'+id+'.json');
 const images=read(root+'images/test/'+id+'.json');
 const actions={0:{changed:[],walls:[],outside:[],garden:d.base.garden,lux:d.base.lux}};
 for(const a of d.actions)actions[a.code]=action(d,a);
 const predictions=sight.filter(t=>t.id===id);
 for(const code of new Set(jobs.filter(j=>j.id===id).map(j=>j.methods.graph.pick))){
  for(const w of actions[code].walls){
   const count=d.nodes.filter(n=>n.wall===w).length;
   assert.equal(predictions.filter(t=>t.code===code&&t.wall===w).length,2*count);
  }
 }
 houses[id]={actions,images,base:d.base,old:d.oldCount,count:d.actions.length,predictions,
  defaultWall:d.nodes.find(o=>o.use==='living').wall};
}
assert.equal(Object.keys(houses).length,48);
const feedback=read(root+'test-feedback.json');
const retry=feedback.jobs.map((j,i)=>{
 assert(j.id===jobs[i].id&&j.target===jobs[i].target);
 assert.deepEqual(j.methods.graph,jobs[i].methods.graph);
 return j.methods.retry;
});
const data={retry,retryStats:feedback.results.stats.retry,jobs,report,houses,example:example(read(root+'diagnosis-limits.json'))};
const html=readFileSync(new URL('./page.html',import.meta.url),'utf8');
assert.equal(html.split('/*DATA*/').length,2);
writeFileSync(root+'index.html',html.replace('/*DATA*/',()=>JSON.stringify(data).replaceAll('<','\\u003c')));
