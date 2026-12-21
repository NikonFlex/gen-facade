import {test,assert} from './gf21-fixtures.mjs';
import {experiment,measure} from '../tools/hybrid/fresh/transfer21.mjs';

const report=experiment();
const mm=x=>Math.round(x*10000)/10;
const sizes=room=>report[room].windows.map(({id,width,t,b})=>[id,mm(width),mm(t-b)]);

test('gf825 · dimensions from schedules, assumed coordinates marked separately',()=>{
 assert.deepEqual(sizes('P'),[['P-W1',1022,1275],['P-W2',685,1050]]);
 assert.deepEqual(sizes('G'),[['G-A',1524,1219.2],['G-B',1219.2,609.6]]);
 assert.deepEqual(sizes('S'),[['S-A',762,609.6],['S-A',762,609.6],['S-D',1828.8,1219.2]]);
 assert.deepEqual(sizes('SL').at(-1),['S-B',914.4,1371.6]);
 assert.deepEqual(report.P.windows.map(w=>w.assumed),[['u','b','t'],['u','b','t']]);
 assert.deepEqual(report.G.windows.map(w=>w.assumed),[['b','t'],[]]);
 assert.deepEqual(report.SL.windows.map(w=>w.assumed),[['u'],['u'],['u']]);
 assert.deepEqual(report.G.windows.map(w=>[w.u,w.b,w.t]),[[10.0188,.8,2.0192],[1.8288,1.4224,2.032]]);
 assert.deepEqual(report.SL.windows.map(w=>w.b),[1.4224,1.4224,.6604]);
});

test('Salinas right · 12 inch pier remains rejected even before decoration',()=>{
 const {windows,runs}=report.S;
 assert.deepEqual(windows.map(w=>w.u),[10.5776,9.5108,1.6764]);
 assert.ok(Math.abs(windows[0].u-windows[1].u-windows[0].width-.3048)<1e-10);
 assert.ok(windows.every(w=>w.t===2.032&&!w.assumed.length));
 assert.equal(runs.length,23);
 for(const r of runs){
  assert.match(r.rejected,/узкий простенок/);
  assert.equal(r.sheet,undefined);
 }
});

test('fixed · each trim independently, both geometry and SVG preserve every window',()=>{
 for(const room of ['P','G','SL']){
  const {windows,runs}=report[room];
  assert.deepEqual(runs.map(r=>r.id),[null,...Array.from({length:22},(_,i)=>37+i)]);
  assert.equal(runs.slice(1).filter(r=>r.applied?.length===windows.length).length,room==='G'?20:21);
  for(const r of runs){
   assert.match(r.sheet,/^[a-f0-9]{64}$/);
   assert.equal(r.geometry.length,windows.length);
   for(const delta of [...r.geometry,...r.svg])assert.deepEqual(delta,[0,0,0,0]);
   assert.equal(r.svg.length,windows.length);
   if(r.id)assert.equal(r.applied.length+r.skipped.length,windows.length);
  }
 }
 assert.deepEqual(experiment(),report);
});

test('a shifted, resized or missing opening cannot score zero displacement',()=>{
 const o={u:1,b:.8,t:2,width:1};
 assert.deepEqual(measure(o,{...o,u:1.002,width:.999,b:.79,t:2.1}),[2,-1,-10,100]);
 assert.throws(()=>measure(o,undefined));
});

test('sheet success alone is insufficient · partial fanlight and missing guards',()=>{
 const fan=report.G.runs.find(r=>r.id===52);
 assert.deepEqual(fan.applied,[0]);
 assert.deepEqual(fan.skipped.map(s=>s.i),[1]);
 for(const room of ['P','G','SL']){
  const guard=report[room].runs.find(r=>r.id===55);
  assert.deepEqual(guard.applied,[]);
  assert.ok(guard.skipped.every(s=>s.reason));
 }
});
