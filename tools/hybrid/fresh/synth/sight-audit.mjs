import {geometryOnly} from './core.mjs';
import assert from 'node:assert/strict';
import lib from './library.json' with {type:'json'};
if(process.argv[2]==='shifts')lib.layout.snapAxes=false;
const plans=Object.keys(lib.plans).concat('wings');
const rows=h=>h.walls.map(w=>w.openings);
console.log('plan seed floor goal total outside aligned planClear clear windows ratio selected'.split(' ').join('\t'));
for(const plan of plans)for(let seed=0;seed<16;seed++){
 const floor=1+seed%2;
 const input={...(plan==='wings'?lib.wingExample:{plan,width:12,depth:8,deck:'none'}),seed};
 const base=geometryOnly(lib,input);
 for(const goal of ['observe','clear','avoid']){
  const sightlines={floor,tolerance:.01,partitions:[],goal};
  const h=geometryOnly(lib,{...input,sightlines});
  const r=h.metrics.sightlines;
  const formats=home=>rows(home).map(row=>row.map(o=>o.kind==='window'?[o.width,o.b,o.t,o.panes]:o));
  assert.deepEqual(formats(h),formats(base));
  if(goal==='observe')assert.deepEqual(rows(h),rows(base));
  const options=h.choice.candidates.filter(c=>!c.rejection&&(goal==='observe'||c.axisBase||c.axisMove)).map(c=>c.through);
  if(goal!=='observe')assert.equal(r.clear,(goal==='clear'?Math.max:Math.min)(...options));
  const copy=geometryOnly(lib,{...input,sightlines,fixed:rows(h),roles:h.brief.roles});
  assert.deepEqual(copy.metrics.sightlines,r);
  assert.deepEqual(rows(copy),rows(h));
  assert.ok(r.clear<=r.planClear&&r.planClear<=r.aligned&&r.aligned<=r.total);
  console.log([plan,seed,floor,goal,r.total,r.outside,r.aligned,r.planClear,r.clear,h.metrics.windows,
   h.metrics.windowRatio.toFixed(5),h.choice.selected].join('\t'));
 }
}
