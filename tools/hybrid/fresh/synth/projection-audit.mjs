import {geometryOnly} from './core.mjs';
import assert from 'node:assert/strict';
import lib from './library.json' with {type:'json'};

const base=lib.projectionExample;
const out=(...values)=>console.log(values.join('\t'));
out('kind','roof','rise','floor','depth','state','area','gap','distance','width','elevationOverlap');
function record(c,kind,roof,rise,reject){
 const d=c.decks[0],fields=[kind,roof,rise,d.floor,d.projection];
 const make=fixed=>geometryOnly(lib,{...c,fixed});
 if(reject){
  assert.throws(()=>make(null),/крыл/);
  out(...fields,'reject','-','-','-','-','-');
  return;
 }
 const h=make(null),p=h.metrics.projection.pairs[0],back=make(h.walls.map(w=>w.openings));
 assert.deepEqual(back.walls,h.walls);
 assert.deepEqual(back.metrics.projection,h.metrics.projection);
 if(kind==='over'){
  assert.equal(p.plan.area,Math.min(3,d.projection)*3);
  assert.ok(Math.abs(p.slabClearance-(3.04-rise))<1e-8);
  assert.ok(!p.elevation.overlap);
 }else{
  assert.equal(p.plan.area,0);
  assert.equal(p.plan.touch,kind==='bay');
  assert.equal(p.elevation.overlap,kind==='bay');
 }
 const fmt=x=>x==null?'-':+x.toFixed(5);
 out(...fields,'ok',...[p.plan.area,p.slabClearance,p.plan.distance,p.elevation.width].map(fmt),+p.elevation.overlap);
}
for(const roof of ['flat','hip','gable','shed']){
 for(const rise of roof==='flat'?[0]:[1.55,2.88,2.89]){
  const wings=[{...base.wings[0],roof,rise}];
  for(const projection of [1.5,3,4]){
   for(const floor of [2,3]){
    const decks=[{...base.decks[0],projection,floor}];
    record({...base,wings,decks},'over',roof,rise,floor===2||rise>2.88);
   }
  }
  record({...base,wings,decks:[{...base.decks[0],floor:2,u:9.5}]},'beside',roof,rise);
 }
}
record(lib.bayExample,'bay','flat',0);
