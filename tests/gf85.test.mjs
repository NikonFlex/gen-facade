import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnostics} from '../tools/hybrid/gf85/quality.mjs';

const old=Array.from({length:6},(_,i)=>({label:'r'+i,pass:true}));
function fixture() {
 const windows=[1,3,5].map(u=>({kind:'window',u,b:1,t:2,width:1}));
 return {walls:[{length:6,openings:windows}],c:{roof:'shed',level:3,floors:1,finish:'entry'},
  planes:[[0,.2,3]],metrics:{finishes:{exposedMain:10,exposed:15,zones:[]}}};
}
test('Порог, пропуски и шесть новых диагностик',()=>{
 const h=fixture();
 assert.equal(diagnostics(old,h).a,100);
 assert.equal(diagnostics(old,h).rules.at(-1).pass,null);
 h.walls[0].openings[1].u=2;
 h.walls[0].openings[1].t=2.2;
 h.walls[0].openings.forEach(w=>w.width=.12);
 h.planes[0][1]=.05;
 h.metrics.finishes.exposedMain=4;
 const z={wall:0,from:1,to:2,bottom:0,top:3,material:'wood',color:'#abcdef',exposed:1};
 h.metrics.finishes.zones=[z,{...z,material:'stone',from:2,to:3}];
 h.walls[0].openings.push({kind:'entry',u:1.5});
 const r=diagnostics(old,h);
 assert.deepEqual(r.rules.slice(6).map(x=>x.pass),Array(6).fill(false));
 assert.equal(r.a,50);
 h.metrics.finishes.zones[1].color='#333333';
 assert.equal(diagnostics(old,h).rules.at(-1).pass,true);
 h.walls[0].openings.splice(0,2);
 assert.equal(diagnostics(old,h).rules[6].pass,null);
});
test('Кандидаты сохраняют дом, отказы и обратимые изменения',async()=>{
 const {computeHouse}=await import('../tools/hybrid/gf85/engine.mjs');
 const {applyPatch}=await import('../tools/hybrid/gf8/gallery/patch.mjs');
 const data=computeHouse('h01');
 assert.deepEqual(data.groups.map(xs=>xs.length),[7,6,7]);
 for(const rows of data.groups) for(const t of rows) {
  if(!t.ok){assert.ok(t.reason);assert.equal(t.patch,null);continue}
  const p=applyPatch(data.project,t.patch);
  assert.deepEqual(p.input.plan,data.project.input.plan);
  assert.equal(t.rules.length,12);
  assert.ok(t.hash && t.feedback);
 }
 assert.equal(data.groups[1][1].s,100);
 assert.ok(data.groups[2][5].facts.japanese);
});
