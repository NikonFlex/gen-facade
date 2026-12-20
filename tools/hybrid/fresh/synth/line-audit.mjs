import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {generate} from './core.mjs';
import {study} from './linework.mjs';
const lib=JSON.parse(readFileSync(process.argv[2]));
const modes={plain:['bars','hatch'],bars:['hatch'],full:[]};
function changed(a,b){
 return Object.keys(a).some(i=>Object.keys(a).some(j=>(a[i]-a[j])*(b[i]-b[j])<0));
}
function audit(h,mode){
 const r=study(h,{wall:0,hide:modes[mode]}),{x,y}=r;
 const flips=[0,2,4].map(i=>+changed(r.boxes[i].delta,r.boxes[i+1].delta));
 for(const p of [x,y])assert.ok(Math.abs(p.raw.reduce((n,k)=>n+k,0)-r.horizontal-r.vertical-r.sloping)<1e-5);
 for(const box of r.boxes)if(mode!=='full'||!h.material.svg)assert.equal(box.delta.hatch,0);
 return [h.c.plan,h.c.material,mode,r.horizontal.toFixed(2),r.vertical.toFixed(2),x.peaks.length,
  x.centres.total,x.centres.hits,x.edges.total,x.edges.hits,y.peaks.length,y.edges.total,y.edges.hits,r.repeat,
  ...r.boxes.map(b=>b.total),...flips].join('\t');
}
console.log('plan material mode H V peaksX axes hitAxes jambs hitJambs peaksY levels hitLevels repeat n100 shift100 n200 shift200 n400 shift400 flip100 flip200 flip400'.split(' ').join('\t'));
for(const plan of Object.keys(lib.plans)){
 const c={plan,deck:'none',grid:'thirds',width:12,depth:8,roof:'gable',casing:'board'};
 const fixed=generate(lib,c).walls.map(w=>w.openings);
 for(const material of Object.keys(lib.materials)){
  const h=generate(lib,{...c,fixed,material});
  assert.deepEqual(h.walls.map(w=>w.openings),fixed);
  for(const mode of Object.keys(modes))console.log(audit(h,mode));
 }
}
