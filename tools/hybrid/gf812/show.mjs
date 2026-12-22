import {readFileSync,writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {generate,elevation21} from '../fresh/synth/core.mjs';
import {sample} from '../gf810/run.mjs';
import {read,lib,proposals} from '../gf88/scan.mjs';

const root='outputs/gf812/',old='outputs/gf811/blind/';
const results=read(root+'results.json'),rows=read(root+'predictions.json');
const screens=[...readFileSync(old+'index.html','utf8').matchAll(/src="(data:image\/svg\+xml;base64,[^"]+)"/g)].map(m=>m[1]);
const prior=read(old+'key.json');
assert.equal(screens.length,2*prior.length);
const replay=prior.map(({id,wall,editedLeft},i)=>{
 const imgs=screens.slice(2*i,2*i+2);
 return {id,wall,imgs:editedLeft?imgs.reverse():imgs,pairs:rows.filter(r=>r.id===id)};
});
const main=[],joint=[];
for(const [id,entries] of Map.groupBy(rows.filter(r=>r.split==='hold'),r=>r.id)){
 const {samples}=read(root+'hold/'+id+'.json');
 for(const r of entries){
  const s=samples.find(v=>v.wall===r.wall);
  assert.deepEqual(s.pair,r.pair);
  const a=s.rows.find(v=>v.name===r.name);
  const imgs=[...s.source,...a.after].map(p=>'data:image/png;base64,'+p);
  (r.name.startsWith('joint')?joint:main).push({id,wall:r.wall,imgs,pairs:[r]});
 }
}
const audit=read(root+'audit.json');
const items=new Map(sample().map(x=>[x.id,x]));
const review=audit.menu.examples.filter(x=>x.advice==='review').map(r=>{
 const {id,wall,name,actual,cnn,template}=r;
 const {project,widths}=items.get(id);
 const after=proposals(project,widths).get(Number(name.slice(6)));
 const imgs=[project,after].map(p=>{
  const h=generate(lib,structuredClone(p.input));
  return 'data:image/svg+xml;base64,'+Buffer.from(elevation21(h,h.walls[wall-1])).toString('base64');
 });
 return {id,wall,name,imgs,maxima:{target:actual,cnn,template}};
});
const html=readFileSync(new URL('page.html',import.meta.url),'utf8');
const data={results,replay,review,main,joint,audit:audit.menu.metrics,actual:audit.menu.n};
writeFileSync(root+'index.html',html.replace('/*DATA*/',()=>JSON.stringify(data).replaceAll('<','\\u003c')));
