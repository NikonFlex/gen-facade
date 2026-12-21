// gf#859. Separate design changes (free → approved) from export (approved → raw).
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {diagnose} from '../arch34/facadeStudy.mjs';
import {record,losses} from '../arch35/joint.mjs';
import {measureFacade} from '../arch35/facade.mjs';
import {compare} from '../corpus36/light.mjs';
import {diff,owners} from '../corpus36/grid.mjs';
import {hash} from '../pool32.mjs';
import {check31} from '../synth/check31.mjs';

const read=file=>JSON.parse(readFileSync(file+'.json','utf8'));
const eps=1e-6;
const steps=x=>{
 const n=Math.round(20*x);
 assert.ok(Math.abs(n/20-x)<=eps,'Проём вне сетки 5 см');
 return n;
};
function formats(h){
 const result=new Set();
 for(const o of h.walls.flatMap(w=>w.openings)){
  const width=steps(o.width),height=steps(o.t)-steps(o.b);
  steps(o.u-o.width/2);
  assert.ok(width>0&&height>0);
  if(o.kind==='window')result.add(width+'×'+height);
  if(o.kind==='entry')assert.equal(width,18);
  if(o.kind==='exit')assert.equal(width,24);
 }
 assert.ok(result.size>=1&&result.size<=3,'Число типоразмеров окна');
 return result.size;
}

export function verifyTransfer({geometry,copy,plan,selected,light}){
 assert.deepEqual(geometry.c.rooms,plan.zones);
 assert.deepEqual(copy.c.rooms,plan.zones);
 assert.deepEqual(geometry.walls.map(w=>w.openings),copy.walls.map(w=>w.openings));
 assert.deepEqual(owners(geometry,plan.zones),owners(copy,plan.zones));
 assert.ok(Array.isArray(geometry.decor.log));
 assert.deepEqual(geometry.decor.log,copy.decor.log);
 assert.deepEqual(geometry.decor.parts,copy.decor.parts);
 // Equal minima alone can hide a brighter non-minimal point. Check the ray inputs too.
 for(const field of ['walls','pts','planes','roofForm','blocks','storeys','platforms','decks','screens']){
  assert.deepEqual(geometry[field],copy[field],field);
 }
 for(const field of ['details','finishes','neighbours']){
  assert.deepEqual(geometry.metrics?.[field],copy.metrics?.[field],field);
 }
 for(const field of ['level','plot','base'])assert.deepEqual(geometry.c[field],copy.c[field],field);
 assert.deepEqual(light,compare(selected,selected,selected));
 return formats(geometry);
}

const fields=['center','width','sill','height'];
const large=w=>Math.max(Math.abs(w.width),Math.abs(w.height))>.25+eps;
const count=(rows,fn)=>rows.filter(fn).length;
const sum=(rows,fn)=>rows.reduce((s,r)=>s+fn(r),0);

function lighting(rows){
 const l=rows.map(r=>r.light);
 return {
  up:count(l,v=>v.after>v.before+eps),down:count(l,v=>v.after<v.before-eps),
  points:sum(l,v=>v.points),darker:sum(l,v=>v.lower),
  worst_fraction:Math.max(0,...l.filter(v=>v.before>0).map(v=>1-v.after/v.before)),
  rays_up:count(l,v=>v.raysAfter>v.raysBefore),rays_down:count(l,v=>v.raysAfter<v.raysBefore),
 };
}

export function totals(houses){
 const rows=Object.values(houses),windows=rows.flatMap(r=>r.windows);
 const values=fn=>Object.fromEntries(fields.map(k=>[k,fn(windows.map(w=>Math.abs(w[k])))]));
 return {
  houses:rows.length,windows:windows.length,
  max_m:values(v=>Math.max(...v)),shift_gt_25cm:values(v=>count(v,x=>x>.25+eps)),
  large_windows:count(windows,large),large_houses:count(rows,r=>r.windows.some(large)),
  pairs:sum(rows,r=>r.pairs),lost:sum(rows,r=>r.lost),
  details_added:sum(rows,r=>r.added.length),details_lost:sum(rows,r=>r.removed.length),
  changed_decor:count(rows,r=>r.added.length||r.removed.length),
  light:lighting(rows),
 };
}

function checkSelected(geometry,selected){
 const {windows,applied}=check31(geometry);
 const openings=geometry.walls.map(w=>w.openings.map(o=>[o.kind,o.u,o.b,o.t,o.width]));
 assert.equal(hash(openings),selected.layout);
 assert.equal(windows,selected.windows);
 assert.deepEqual(applied,selected.applied);
}

export function design(free,geometry,plan,selected){
 assert.deepEqual(free.pts,geometry.pts);
 assert.deepEqual(owners(free,plan.zones),owners(geometry,plan.zones));
 checkSelected(geometry,selected);
 const before=record('free',diagnose(free,plan,new Map()),measureFacade(free),[]);
 const light=compare(before,selected,before);
 const {lost:removed,added}=losses(before,selected);
 const delta=diff(free,geometry);
 assert.equal(delta.windows.length,selected.windows);
 return {...delta,added,removed,light,axesBefore:before.axes,axesAfter:selected.axes,
  luxBefore:before.lux,luxAfter:selected.lux,raysBefore:before.rays,raysAfter:selected.rays};
}

function inspect(dest,id,light){
 const src=dest+'/source/houses/'+id+'/',raw=dest+'/raw/'+id+'/';
 const plan=read(src+'plan'),audit=read(src+'audit'),{selected}=audit;
 assert.equal(audit.id,id);
 assert.deepEqual(plan,read(raw+'plan'));
 const {geometry}=read(src+'observed'),copy=read(raw+'observed').geometry;
 const sizes=verifyTransfer({geometry,copy,plan,selected,light});
 return {sizes,...design(read(src+'free'),geometry,plan,selected)};
}

function run(dest){
 const light=read(dest+'/light'),houses={};
 const keys=Array.from({length:48},(_,i)=>'h'+String(i+1).padStart(2,'0'));
 assert.deepEqual(Object.keys(light).sort(),keys);
 for(const id of keys){
  try{houses[id]=inspect(dest,id,light[id]);}
  catch(e){throw Error(id+' · '+e.message,{cause:e});}
 }
 const result={totals:totals(houses),houses};
 writeFileSync(dest+'/design.json',JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(result.totals);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)run(process.argv[2]);
