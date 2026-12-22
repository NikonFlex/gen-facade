import test from 'node:test';
import assert from 'node:assert/strict';
import {better, menuBest} from '../tools/hybrid/gf87/select.mjs';
import {adjustRhythm} from '../tools/hybrid/gf87/windows.mjs';

const sample={ok:true,points:[50,0],s:50,a:75,facts:{belt:true},
 rules:[true,false,null].map(pass=>({pass}))};
test('each goal and applicable checks survive a correction',()=>{
 const next={...sample,s:100,points:[50,50]};
 assert.ok(better(sample,next));
 assert.ok(!better(sample,{...next,points:[0,70],s:70}));
 assert.ok(!better(sample,{...next,facts:{belt:false}}));
 for(const flags of [[false,true,null],[true,null,null],[true,true,false]])
  assert.ok(!better(sample,{...next,rules:flags.map(pass=>({pass}))}));
 assert.equal(menuBest(sample,[{ok:false},next,next]),next);
});
test('move aligned axes together keeping doors, floor and room bounds',()=>{
 const row=[1,3,7].map(u=>({kind:'window',u,b:1,t:2,width:1}));
 const door={kind:'entry',u:9,b:0,t:2,width:1};
 const fixed=[[...row,door,...row.map(o=>({...o,b:4,t:5}))]];
 const rooms=[1,2].map(floor=>({wall:0,from:0,to:10,floor}));
 const p={input:{fixed,level:3,rooms}};
 const out=adjustRhythm(p,[10],0);
 const wins=out.input.fixed[0];
 assert.deepEqual(wins.slice(0,3).map(o=>o.u),wins.slice(4).map(o=>o.u));
 assert.deepEqual(wins[3],door);
 assert.notDeepEqual(wins,fixed[0]);
 assert.equal(fixed[0][1].u,3);
 assert.ok(Math.abs(wins[2].u+wins[0].u-2*wins[1].u)/((wins[2].u-wins[0].u)/2)<=.35+1e-8);
});
test('extra permission switches materialization on while retaining door, site and all other locks',async()=>{
 const {windowPermission}=await import('../tools/hybrid/gf87/optional.mjs');
 const {readFileSync}=await import('node:fs');
 const source=readFileSync('tools/hybrid/gf82/inspect.mjs','utf8');
 const changed=windowPermission(source);
 assert.match(changed,/if \(key !== 'fixed' && !allowed.has\(key\)\)/);
 assert.match(changed,/const fixedChanged = !same/);
 assert.match(changed,/if \(fixedChanged && !windowsMaterialized/);
 assert.match(changed,/\.\.\.JOB_FAMILIES\[job\], 'window'/);
 assert.throws(()=>windowPermission(changed));
});
test('window bound counts frozen failures once and never assumes movable gutters are fixed',async()=>{
 const {locked}=await import('../tools/hybrid/gf87/report.mjs');
 const row={rules:Array.from({length:12},()=>({pass:false})),facts:{roof:'flat'}};
 assert.deepEqual(locked('roof',row),[0,1,2,6,7,8]);
 assert.deepEqual(locked('color',row),[0,1,2,6,7,8,3]);
 assert.deepEqual(locked('garden',row),[3]);
 row.facts.roof='hip';
 assert.deepEqual(locked('garden',row),[]);
});
test('supplementary pitch search starts at the first grid point above the diagnostic angle',async()=>{
 const {heights}=await import('../tools/hybrid/gf87/repair.mjs');
 assert.deepEqual(heights(1,5.51869411505623),[1.1,1.15,1.2]);
 assert.deepEqual(heights(1,3.9316714800222363),[1.55,1.6,1.65]);
 assert.throws(()=>heights(1,0));
});
