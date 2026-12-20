import {geometryOnly} from './core.mjs';
import lib from './library.json' with {type:'json'};
import assert from 'node:assert/strict';
const plans=[...Object.keys(lib.plans),'wings'];
const fixed=h=>h.walls.map(w=>w.openings);
const tidy=v=>v===null?'-':v.toFixed(5);
console.log('plan seed mode rightWalls windows run perMetre medianArea windowShare openShare glassShare allWindows'.split(' ').join('\t'));
for(const plan of plans)for(let seed=0;seed<12;seed++){
 const c={...(plan==='wings'?lib.wingExample:{plan,width:12,depth:8,deck:'none'}),seed};
 const right=plan==='wings'?[1,5]:plan==='cut'?[1,2]:[1];
 const streets={front:[0],right},plot={front:180,bounds:[-5,-8,21,17],streets};
 const first=geometryOnly(lib,{...c,plot:{...plot,streets:{front:[0]}}});
 assert.deepEqual(fixed(first),fixed(geometryOnly(lib,c)));
 const corner=geometryOnly(lib,{...c,plot});
 const turned=geometryOnly(lib,{...c,plot:{...plot,front:90}});
 assert.deepEqual(fixed(corner),fixed(turned));
 const modes={single:{fixed:fixed(first),roles:first.brief.roles},corner:{},dense:{plot:{...plot,density:{E:1.75,NE:1.75}}}};
 for(const [mode,config] of Object.entries(modes)){
  const h=geometryOnly(lib,{...c,plot,...config});
  const m=h.metrics.plot,d=m.streets.right;
  assert.equal(m.public.windows+m.other.windows,h.metrics.windows);
  assert.equal(Object.values(m.sectors).reduce((a,v)=>a+v.windows,0),h.metrics.windows);
  assert.equal(d.medianArea===null,d.windows===0);
  const copy=geometryOnly(lib,{...h.c,fixed:fixed(h),roles:h.brief.roles});
  assert.deepEqual(fixed(copy),fixed(h));
  assert.deepEqual(copy.metrics.plot,m);
  console.log([plan,seed,mode,right.join(','),d.windows,...[d.run,d.perMetre,d.medianArea,d.windowShare,d.openShare,d.glassShare].map(tidy),
   h.metrics.windows].join('\t'));
 }
}
