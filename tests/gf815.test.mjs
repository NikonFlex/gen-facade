import assert from 'node:assert/strict';
import test from 'node:test';
import {guard,topology,selectFresh} from '../tools/hybrid/gf815/scan.mjs';
test('typed edges cross storeys and walls without making unrelated windows neighbours',()=>{
 const nodes=[[0,1,2],[0,1,8],[0,2,2],[1,1,2]].map(([wall,floor,u],i)=>({
  wall,floor,u,width:1,height:1.5,room:i<2?'a':String(i),axes:[5]
 }));
 const edges=topology(nodes,.01);
 assert.deepEqual(edges.axis,[[0,2]]);
 assert.deepEqual(edges.mirror,[[0,1]]);
 assert.deepEqual(edges.neighbour,[[0,1]]);
 assert.deepEqual(edges.room,[[0,1]]);
 assert.equal(edges.size.length,6);
});
test('new failed rules and lost decoration veto successful geometry',()=>{
 const base={flags:[null,true,false]};
 const answer={ok:true,flags:[true,true,false]};
 assert.equal(guard(base,answer,[]).ok,true);
 assert.equal(guard(base,answer,[{id:2}]).ok,false);
 assert.equal(guard(base,{...answer,flags:[false,true,true]},[]).ok,false);
 assert.equal(selectFresh([{key:'a'},{key:'b'},{key:'b'}],new Set(['a'])).length,1);
});
test('visual model receives only horizontal changes and no target coordinates',async()=>{
 const {eligibility}=await import('../tools/hybrid/gf815/eyes.mjs');
 const o={kind:'window',u:1,b:.9,t:2,width:1};
 const row=[o,{...o,u:3}];
 assert.equal(eligibility(row,row),'same');
 assert.equal(eligibility(row,[{...o,u:1.1},row[1]]),'horizontal');
 assert.equal(eligibility(row,[{...o,t:2.1},row[1]]),'vertical');
 assert.equal(eligibility([o],[{...o,width:1.2}]),'single');
});
test('audit refuses duplicate, unmeasured, vetoed and suboptimal picks',async()=>{
 const {verifyChoice}=await import('../tools/hybrid/gf815/audit.mjs');
 const base={lux:200,a:80,garden:false,ok:true};
 const actions=[1,2].map(code=>({code,x:{shift:0,delta:code},result:{...base,lux:200+code*10,garden:true}}));
 const doc={base,actions};
 const trace=actions.map(a=>({code:a.code,reason:''}));
 const run={trace,pick:2,s:100,a:80};
 verifyChoice(doc,10,run);
 assert.throws(()=>verifyChoice(doc,10,{...run,trace:trace.slice(0,1)}));
 assert.throws(()=>verifyChoice(doc,10,{...run,trace:[trace[0],...trace]}));
 assert.throws(()=>verifyChoice(doc,10,{...run,pick:1,s:65}));
 assert.throws(()=>verifyChoice(doc,10,{...run,trace:[trace[0],{...trace[1],vision:{veto:true}}]}));
});
test('last call is reserved before seeing a possible fourth success',async()=>{
 const {reserve}=await import('../tools/hybrid/gf815/reserve.mjs');
 const base={lux:200,a:80,garden:false,ok:true};
 const garden={code:5,result:{...base,garden:true},x:{delta:0,shift:0}};
 const run={pick:4,s:100,a:80,trace:[1,2,3,4].map(code=>({code,reason:code===4?'':'нет'}))};
 const alt=reserve(run,base,garden);
 assert.equal(alt.s,30);
 assert.equal(alt.trace[3].code,5);
 assert.equal(run.trace[3].code,4);
 assert.equal(reserve(run,{...base,garden:true},garden),run);
 run.trace[0].reason='';
 assert.equal(reserve(run,base,garden),run);
});
