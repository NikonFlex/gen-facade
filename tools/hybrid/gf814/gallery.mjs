import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {root} from './render.mjs';

const read=file=>JSON.parse(readFileSync(root+file+'.json'));
const {hold:summary}=read('results');
const {simulation}=read('diagnostics');
const cases=[],seen=new Set();
function add(split,r,p){
 if(!r||seen.has(r.key.join()))return;
 assert.deepEqual(p.key,r.key);
 seen.add(r.key.join());
 const [id,w,i]=r.key;
 const wall=read(split+'/'+id).samples.find(v=>v.w===w);
 const {box,source,before}=wall;
 const {after,image}=wall.rows[i];
 cases.push({...r,box,source,before,after,image,edges:p.net});
}

for(const split of ['hold','replay']){
 const rows=read(split+'-cases'),preds=read(split+'-predictions');
 const pick=fn=>{const i=rows.findIndex(fn);if(i!==-1)add(split,rows[i],preds[i])};
 if(split==='hold'){
  for(const name of ['one10','axis10','balanced','width10','row','wall']){
   pick(r=>r.key[0]==='521-h22'&&r.key[1]===1&&r.name===name);
  }
  pick(r=>r.key[0]==='521-h02'&&r.key[1]===1&&r.name==='balanced');
  for(const name of ['axis10','balanced'])pick(r=>r.key[0]==='521-h20'&&r.key[1]===0&&r.name===name);
  pick(r=>r.truth.vertical===null&&r.truth.mirror>0);
  pick(r=>r.name==='one80'&&r.net.exact);
  pick(r=>!r.template.exact&&r.net.exact);
 }else{
  for(const id of ['501-h13','501-h15','511-h06'])pick(r=>r.key[0]===id&&r.travel>= (id==='511-h06'?5:100));
 }
 for(const field of ['mirror','vertical']){
  pick(r=>r.truth[field]>0&&!r.net[field]);
  pick(r=>!r.truth[field]&&r.net[field]>0);
 }
 pick(r=>!r.net.exact);
}
const template=readFileSync(new URL('./page.html',import.meta.url),'utf8');
assert.deepEqual(cases.slice(0,3).map(c=>c.name),['one10','axis10','balanced']);
const audit=read('audit');
const data={cases,summary,choices:simulation.summary,audit};
writeFileSync(root+'index.html',template.replace('/*DATA*/',()=>JSON.stringify(data).replaceAll('<','\\u003c')));
console.log('examples',cases.length);
