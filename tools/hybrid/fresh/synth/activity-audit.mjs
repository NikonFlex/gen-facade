import {geometryOnly} from './core.mjs';
import lib from './library.json' with {type:'json'};
import assert from 'node:assert/strict';
const c=lib.activityExample;
const item=(use,x,y)=>({room:'Студия',id:use==='kitchen'?'Плита':'Диван',x,y,use});
const cfg=(items,t=.1,parts=[])=>({activity:{floor:1,tolerance:t,items},sightlines:{floor:1,tolerance:t,partitions:parts}});
function run(o){
 const h=geometryOnly(lib,{...c,activity:o.activity,sightlines:o.sightlines});
 assert.deepEqual(h.walls.map(w=>w.openings),c.fixed);
 const r=geometryOnly(lib,{...c,activity:{...o.activity,items:[...o.activity.items].reverse()},sightlines:o.sightlines});
 assert.deepEqual(r.metrics.activity,h.metrics.activity);
 return h.metrics.activity;
}
const rows=[];
function add(name,o,expected){
 const a=run(o);
 const got=[a.summary.match,a.summary.mismatch,a.summary.unknown];
 assert.deepEqual(got,expected,name);
 assert.equal(a.summary.total,2,name);
 assert.deepEqual(a.rooms.map(v=>v.windows),[2]);
 rows.push([name,...got,a.plan]);
}
const base=[item('kitchen',3,2),item('living',9,2)];
add('perm:kitchen@3,living@9',cfg(base),[2,0,0]);
add('perm:kitchen@9,living@3',cfg([item('kitchen',9,2),item('living',3,2)]),[0,2,0]);
add('tie:y2/2.01:t.1',cfg([item('kitchen',6,2),item('living',6,2.01)],.1),[0,0,2]);
add('tie:y2/2.01:t0',cfg([item('kitchen',6,2),item('living',6,2.01)],0),[1,1,0]);
add('depth:4',cfg([item('kitchen',3,4),item('living',9,4)]),[2,0,0]);
add('depth:sameX:2/4',cfg([item('kitchen',3,2),item('living',3,4)]),[1,1,0]);
add('plan:null',cfg(base,.1,null),[0,0,2]);
const solid={a:[6,.1],b:[6,7.9],doors:[]};
const pitems=[item('kitchen',9,4),item('living',9,2)];
add('partition:solid',cfg(pitems,.1,[solid]),[1,0,1]);
const edge=cfg([item('kitchen',3,.8),item('living',3.75,.4)],.01);
add('centre',edge,[2,0,0]);
edge.activity.samples=9;
add('width',edge,[1,1,0]);
const head=['case','match','mismatch','unknown','plan'];
console.log([head,...rows].map(r=>r.join('\t')).join('\n'));
