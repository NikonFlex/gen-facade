import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {guard,failures,selectJoint} from './joint.mjs';
import {schedule} from './blind/survey.mjs';

const root=process.argv[2];
const read=name=>JSON.parse(readFileSync(root+'/'+name+'.json'));
const cards=read('projects'),audits=cards.map(c=>read('houses/'+c.id+'/audit'));
const sum=xs=>xs.reduce((a,b)=>a+b,0);
const count=xs=>Object.fromEntries(Object.entries(Object.groupBy(xs,x=>x)).map(([k,a])=>[k,a.length]));
const number=fn=>audits.filter(fn).length;
const changed=audits.filter(r=>r.base.layout!==r.selected.layout);
const ratio=([n,m])=>m?n/m:null;
const measures={light:r=>r.light,axes:r=>r.axes,view:r=>r.privateRays,
 rhythm:r=>ratio(r.quality.rhythm),mirror:r=>r.quality.mirror,outlets:r=>r.outlets};
function delta(rows,get){
 const data=rows.map(({base,selected})=>[get(base),get(selected)]).filter(a=>a.every(Number.isFinite));
 return {n:data.length,up:data.filter(([a,b])=>b>a+1e-8).length,down:data.filter(([a,b])=>a>b+1e-8).length};
}
function checks(key){
 const data=audits.map(a=>a[key]);
 const totals=k=>[0,1,2].map(i=>sum(data.map(r=>r[k][i])));
 return {windows:sum(data.map(r=>r.windows)),counts:totals('counts'),failed:totals('checks'),
  violations:sum(data.map(failures)),houses:data.filter(r=>failures(r)>0).length,
  noHits:data.filter(r=>!r.codes.length).length};
}
for(const [i,a] of audits.entries()){
 assert.equal(cards[i].id,a.id);
 assert.deepEqual(guard(a.base,a.selected),[]);
 assert.equal(a.tries[0].layout,a.base.layout);
 const pick=selectJoint(a.base,a.tries);
 assert.equal(pick.name,a.pick);
 assert.equal(pick.layout,a.selected.layout);
 assert.equal(a.selected.layout,a.comparison.final.layout);
 assert.deepEqual(a.selected.codes,cards[i].evidence.house);
}
const tries=audits.flatMap(r=>r.tries);
const falls=changed.flatMap(a=>a.losses.light.map(id=>{
 const from=a.base.lux[id],to=a.selected.lux[id];
 return {id:a.id,room:id,from,to,loss:1-to/from};
})).sort((a,b)=>b.loss-a.loss);
const strict=audits.filter(a=>a.tries.some(v=>!v.error&&!guard(a.base,v).length&&failures(v)<failures(a.base)&&
 Object.keys(a.base.lux).every(k=>v.lux[k]>=a.base.lux[k]-1e-8)&&
 Object.keys(a.base.rays).every(k=>v.rays[k]<=a.base.rays[k]))).map(a=>a.id);
const locks=audits.map(a=>a.tries[0]);
const result={training:false,houses:cards.length,attempts:tries.length,
 invalid:count(tries.filter(t=>t.error).map(t=>t.error)),
 changed:changed.map(r=>r.id),known:changed.filter(r=>r.known).map(r=>r.id),
 lockCodesChanged:locks.filter((v,i)=>JSON.stringify(v.applied)!==JSON.stringify(audits[i].base.applied)).length,
 block:count(tries.flatMap(t=>t.blocked??[])),
 controls:{previous:checks('base'),first35:checks('first35'),joint:checks('selected')},
 delta:Object.fromEntries(Object.entries(measures).map(([k,fn])=>[k,delta(changed,fn)])),
 rooms:{points:sum(audits.map(r=>Object.keys(r.base.lux).length)),lower:falls.length,
  houses:number(a=>a.losses.light.length),worst:falls[0],view:number(a=>a.losses.view.length),strictPostHoc:strict},
 decor:{attempts:sum(audits.map(r=>r.styles.length)),changed:audits.filter(r=>r.styleChange).map(r=>r.id),
  lost:number(a=>a.losses.lost.length),added:number(a=>a.losses.added.length)},
 questions:schedule(cards).length,ids:cards.map(c=>[c.id,c.hash])};
console.log(JSON.stringify(result,null,2));
