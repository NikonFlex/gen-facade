// Run with the same catalog and final houses.json as the integrated studio.
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {generate} from './synth/core.mjs';
import {stairSpec} from './synth/approach.mjs';
import {alternatives,entrance,plots,styles,validate} from './synth/yard.mjs';
import {compareYards} from './synth/yardChoice.mjs';
import {recommendGarden} from './synth/garden24.mjs';
import {basePlan,verifyPlan} from './plan23.mjs';

const [lib,series]=process.argv.slice(2).map(p=>JSON.parse(readFileSync(p)));
assert.ok(series.comparison);
assert.equal(new Set(series.cards.map(c=>c.id)).size,480);
const footprints=new Set();
let layouts=0,locked=0,rayPlans=0;
for(const [i,card] of series.cards.entries()){
 const h=generate(lib,card.input);
 const base=basePlan(lib,h.c.plan,h.c.floors);
 const stair=stairSpec(h);
 const entry=h.metrics.details[0].items.find(o=>o.kind==='entry');
 assert.ok(Math.abs(stair.x-entry.inner.u)<1e-6);
 // Layout uses the footprint, landing and stair. Optical calculations use the full house.
 const key=JSON.stringify(entrance(h));
 if(!footprints.has(key)){
  footprints.add(key);
  console.error(card.id,footprints.size);
  for(const plot of plots)for(const style of styles)for(const sign of [-1,0,1]){
   const choices=alternatives(plot,style,sign,h);
   assert.ok(choices.length);
   for(const plan of choices){
    validate(plan);
    const [x,z,u]=plan.zones.entry;
    assert.equal((x+u)/2,stair.x);
    assert.equal(z,stair.foot);
    layouts++;
   }
  }
 }
 const rows=compareYards(h,plots[i%plots.length],styles[recommendGarden(card.style).index],{sign:i%3-1});
 for(const r of rows){
  assert.ok([r.sun,r.street,r.view].every(v=>v>=0&&v<=100)&&r.path>stair.foot);
  rayPlans++;
 }
 verifyPlan(base,h,card.locked);
 if(card.locked)locked++;
}
console.log({cards:series.cards.length,locked,geometries:footprints.size,layouts,rayPlans});
