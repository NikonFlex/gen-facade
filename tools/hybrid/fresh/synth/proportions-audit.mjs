import {geometryOnly} from './core.mjs';
import {proportions} from './proportions.mjs';
import lib from './library.json' with {type:'json'};
import assert from 'node:assert/strict';
const c=lib.lightExample;
const preserves=['opening','glass'],ratios=[.75,1,1.3,1.6],shifts=[-1,0,1];
const snap=JSON.stringify(c.daylight.points);
const n=x=>{assert.equal(typeof x,'number');assert.ok(Number.isFinite(x));return x;};
const eq=(x,y,m)=>assert.ok(Math.abs(n(x)-n(y))<=1e-7,m);
const bt=o=>[n(o.b),n(o.t)];
const gross=o=>{const [b,t]=bt(o);return n(o.width)*(t-b);};
const rest=g=>g.walls.map((w,i)=>i===0?w.openings.slice(1):w.openings);
const run=(step,preserve,ratio,shift)=>{
  const h=geometryOnly(lib,{...c,daylight:{...c.daylight,step}});
  const oh=h.walls[0].openings[0];
  const other=JSON.stringify(rest(h)),baseGross=gross(oh);
  const baseGlass=n(h.metrics.details[0].items[0].glass);
  const a=geometryOnly(lib,proportions(h,{wall:0,floor:1,u:3,preserve,ratio,shift,centerHeight:1.5}));
  assert.equal(JSON.stringify(a.c.daylight.points),snap);
  assert.equal(JSON.stringify(rest(a)),other);
  const oa=a.walls[0].openings[0],[b,t]=bt(oa),w=n(oa.width);
  eq((t-b)/w,ratio,'ratio');eq(oa.u,3+shift,'u');eq((t+b)/2,1.5,'centerHeight');
  if(preserve==='opening')eq(gross(oa),baseGross,'gross');
  else eq(a.metrics.details[0].items[0].glass,baseGlass,'glass');
  const glass=n(a.metrics.details[0].items[0].glass),g=n(gross(oa));
  const lux=a.metrics.daylight.points.map(p=>n(p.lux));
  assert.equal(lux.length,3);for(const x of lux)assert.ok(x>=0,'lux');
  return {gross:g,glass,lux};
};
const rows=[];
for(const preserve of preserves)for(const ratio of ratios)for(const shift of shifts){
  const coarse=run(.1,preserve,ratio,shift),fine=run(.05,preserve,ratio,shift);
  const md=Math.max(...fine.lux.map((x,i)=>Math.abs(x-coarse.lux[i])));
  rows.push([preserve,ratio,shift,fine.gross,fine.glass,...fine.lux,n(md)].join('\t'));
}
console.log(['preserve','ratio','shift','gross','glass','lux0','lux1','lux2','maxStepDiff'].join('\t'));
console.log(rows.join('\n'));
