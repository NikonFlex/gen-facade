import {geometryOnly} from './core.mjs';
import lib from './library.json' with {type:'json'};
import assert from 'node:assert/strict';
console.log('plan profile seed mode windows gross glass exitGlass known openable inversions'.split(' ').join('\t'));
for(const plan of [...Object.keys(lib.plans),'wings','rooms'])for(const profile of Object.keys(lib.profiles))for(let seed=0;seed<3;seed++){
 const config=plan==='rooms'?lib.operableExample:plan==='wings'?lib.wingExample:{plan,width:12,depth:8,deck:'both'};
 const h=geometryOnly(lib,{...config,profile,seed,operable:null}),fixed=h.walls.map(w=>w.openings);
 const modes=['unknown','fixed','slide','swing',...plan==='rooms'?['mixed']:[]];
 for(const mode of modes){
  const operable=mode==='mixed'?config.operable:{preset:mode};
  const b=geometryOnly(lib,{...h.c,operable,fixed,roles:h.brief.roles}),r=b.metrics.operable;
  assert.deepEqual(b.walls.map(w=>w.openings),fixed);
  assert.deepEqual(b.metrics.details,h.metrics.details);
  assert.ok(Math.abs(r.glassArea-h.metrics.glassArea)<1e-8);
  assert.ok(r.knownArea<=r.glassArea+1e-8);
  if(mode==='slide')assert.ok(r.knownArea<=r.glassArea/2+1e-8);
  if(mode==='mixed')assert.equal(r.inversions,1);
  console.log([plan,profile,seed,mode,r.windows,...[r.windowArea,r.glassArea,r.exitGlass,r.knownArea,r.openableArea]
   .map(v=>v===null?'-':v.toFixed(5)),r.inversions].join('\t'));
 }
}
