import {geometryOnly} from './core.mjs';
import lib from './library.json' with {type:'json'};
import assert from 'node:assert/strict';
const src=lib.screenExample,panel=src.screens[0];
const site={gate:1.2,depth:8,width:1,gateWidth:1.6};
const round=x=>x===null?'-':x.toFixed(5);
console.log('plan front mode height length ratio visible noPanels room door path hour shade'.split(' ').join('\t'));
for(const plan of ['bar','cut','court'])for(const front of [90,180,270]){
 const sunStudy={...src.sunStudy,front};
 const config={...src,site,plan,sunStudy};
 const reference=geometryOnly(lib,{...config,screens:[]});
 const fixed=reference.walls.map(w=>w.openings);
 const cases=[['none',[]]];
 for(const height of [.8,1.9]){
  for(const near of [0,.5])cases.push([near?'free':'extension',[{...panel,height,near,far:near+2.4}]]);
 }
 for(const [mode,screens] of cases){
  const h=geometryOnly(lib,{...config,keep:[],fixed,roles:reference.brief.roles,screens});
  const m=h.metrics,v=m.views,a=m.approach,b=m.screens?.[0];
  assert.deepEqual(h.walls.map(w=>w.openings),fixed);
  assert.deepEqual(a.yard,reference.metrics.approach.yard);
  assert.equal(v.seat.without,reference.metrics.views.seat.clear);
  assert.equal(mode,b?.kind??'none');
  assert.ok(Math.abs(v.deck.sampleArea+(b?.footprint??0)-18)<1e-8);
  m.shade.hours.forEach((s,i)=>{
   const old=reference.metrics.shade.hours[i].glass.shade;
   if(old!==null)assert.ok(s.glass.shade>=old-1e-8);
   console.log([plan,front,mode,screens[0]?.height??0,b?.length??0,round(b?.ratio??0),
    v.seat.clear,v.seat.without,v.street.clear,round(a.visible),round(a.length),sunStudy.hours[i],round(s.glass.shade)].join('\t'));
  });
 }
}
