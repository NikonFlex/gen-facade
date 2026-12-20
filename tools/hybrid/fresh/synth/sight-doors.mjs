import {geometryOnly} from './core.mjs';
import lib from './library.json' with {type:'json'};
import assert from 'node:assert/strict';
const {sightlines,keep,...c}=lib.sightExample;
const first=geometryOnly(lib,{...c,keep});
const fixed=first.walls.map(w=>w.openings);
console.log('move\theight\taligned\tplanClear\tclear\tstatus');
for(const move of [-.6,-.55,-.4,0,.4,.55,.6])for(const top of [.6,.7,.8,2.1]){
 const p=structuredClone(sightlines.partitions[0]),d=p.doors[0];
 d.from+=move;d.to+=move;
 d.top=top;
 // Keep the interior divider clear of the street doorway.
 p.a[1]=.25;
 for(const z of p.doors){z.from+=.75;z.to+=.75}
 const h=geometryOnly(lib,{...c,fixed,sightlines:{...sightlines,partitions:[p]}});
 assert.deepEqual(h.walls.map(w=>w.openings),fixed);
 const r=h.metrics.sightlines,inside=Math.abs(move)<.55;
 assert.equal(r.planClear,1+Number(inside));
 assert.equal(r.clear,Number(inside&&top>.7));
 const sample=r.pairs.find(item=>item.a&&Math.abs(item.a[1]-2)<1e-8);
 console.log([move,top,r.aligned,r.planClear,r.clear,sample.status].join('\t'));
}
