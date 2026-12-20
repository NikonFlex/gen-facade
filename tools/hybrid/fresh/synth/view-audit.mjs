import {geometryOnly} from './core.mjs';
import assert from 'node:assert/strict';
import lib from './library.json' with {type:'json'};
const sightlines={floor:1,tolerance:.1,partitions:[]};
const scenarios=Object.keys(lib.plans).map(plan=>[plan,{...lib.viewExample,plan},lib.viewExample.viewStudy]);
for(const wall of [3,5])scenarios.push(['veranda'+wall,lib.verandaExample,{wall,floor:1,deck:1,eye:[wall===3?2.1:3.3,1,1.55]}]);
scenarios.push(['approach',lib.siteExample,{floor:1,wall:0,eye:[3,2,1.5],deck:0,observers:'approach'}]);
console.log('plan seed curtain observers clear open deckArea windowArea exitArea coarseArea'.split(' ').join('\t'));
for(const [plan,c,v] of scenarios)for(let seed=0;seed<3;seed++){
 const h=geometryOnly(lib,{...c,viewStudy:null,seed,sightlines});
 const fixed=h.walls.map(w=>w.openings);
 const run=(curtain,step)=>{
  const b=geometryOnly(lib,{...h.c,fixed,roles:h.brief.roles,viewStudy:{...v,curtain,step}});
  assert.deepEqual(b.walls.map(w=>w.openings),fixed);
  return b.metrics.views;
 };
 let previous;
 for(const curtain of [0,.5,.6,1]){
  const {street:s,deck:d}=run(curtain,.1),coarse=run(curtain,.2);
  assert.deepEqual(s,coarse.street);
  assert.equal(d.clear,d.window+d.exit);
  if(previous){
   assert.ok(d.clear<=previous.d.clear&&s.clear<=previous.s.clear);
   assert.equal(d.open,previous.d.open);
  }
  if(curtain===1)assert.equal(d.clear+s.clear,0);
  previous={d,s};
  console.log([plan,seed,curtain,s.total,s.clear,s.open,...[d.area,d.window*d.du*d.dv,d.exit*d.du*d.dv,coarse.deck.area].map(n=>n.toFixed(5))].join('\t'));
 }
}
