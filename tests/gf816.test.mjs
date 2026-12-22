import assert from 'node:assert/strict';
import test from 'node:test';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {lib,read} from '../tools/hybrid/gf88/scan.mjs';
import {screen} from '../tools/hybrid/gf810/menu.mjs';
import {expand,margin} from '../tools/hybrid/gf816/menu.mjs';

test('area cap and headroom are resolved together across a pair of windows',()=>{
 const xs=[{kind:'window',width:1.5,b:.3,t:2.55},{kind:'window',width:1.5,b:.3,t:2.55}];
 assert.equal(margin(xs,[0,1],6.75,.2,.1),.4);
 assert.equal(margin(xs,[0,1],20,.2,.1),0);
});

test('proposals preserve the whole composition and leave the input and doors untouched',()=>{
 for(const id of ['h29','h40']){
  const project=read('outputs/gf815/series/source/houses/'+id+'/project.json');
  const h=generate(lib,structuredClone(project.input));
  const item={project,widths:h.walls.map(w=>w.length)};
  const original=structuredClone(project);
  const a=expand(item,h,new Set());
  assert.deepEqual(project,original);
  assert(a.options.length>0&&a.options.length<=12);
  assert.equal(new Set(a.options.map(x=>JSON.stringify(x.x.coords))).size,a.options.length);
  for(const opt of a.options){
   assert.deepEqual(screen(h,opt.project),[]);
   const p=structuredClone(project);
   p.input.fixed=opt.project.input.fixed;
   p.yard.garden='3';
   assert.deepEqual(opt.project,p);
   assert.equal(opt.hint.length,6);
   assert(opt.hint.every(Number.isFinite));
  }
  if(id==='h29')assert(a.options.some(o=>o.x.down<0&&o.x.dw>0));
  const seen=new Set(a.options.map(o=>JSON.stringify(o.project.input.fixed)));
  assert(expand(item,h,seen).options.every(o=>!seen.has(JSON.stringify(o.project.input.fixed))));
 }
});

test('fresh sample excludes repeated outlines before collecting labels',async()=>{
 const {fresh}=await import('../tools/hybrid/gf816/scan.mjs');
 const list=fresh();
 assert.equal(list.length,48);
 assert.equal(new Set(list.map(d=>d.key)).size,list.length);
 assert(list.every(d=>d.id.startsWith('541-')));
});

test('deficit uses valid choices only and keeps both failed and partial alternatives',async()=>{
 const {explain}=await import('../tools/hybrid/gf816/limits.mjs');
 const row={base:{lux:200,garden:false,a:90},oldCount:2,
  actions:[{code:5,result:{ok:true,lux:200,garden:true,a:90}},
   {code:1,result:{ok:false,reason:'декор',flags:[{id:41,kind:'lost',wall:2}]}},
   {code:1000,result:{ok:true,lux:220,garden:true,a:90}}]};
 const d=explain(row,15);
 assert.equal(d.old.pick,5);
 assert.equal(d.best.pick,1000);
 assert.equal(d.shortLux,10);
 assert.equal(d.full,false);
 assert.equal(explain(row,10).full,true);
 assert.match(d.refused[0].reason,/Верхние перемычки/);
 assert.throws(()=>explain({...row,actions:[{code:1,result:{ok:false}}]},10));
});

test('images use only changed walls and cover independently moving boundaries',async()=>{
 const {changed,reconstruct}=await import('../tools/hybrid/gf816/frames.mjs');
 const o={kind:'window',u:2,b:.3,t:2.5,width:1.6,panes:2};
 const p={input:{fixed:[[o],[o]]},yard:{garden:'0'}};
 const a={x:{coords:[[[2,.3,2.5,1.6]],[[2,.4,2.6,1.6]]]}};
 const nodes=[{...o,wall:0,index:0},{...o,wall:1,index:0}];
 assert.deepEqual(changed(nodes,a),[1]);
 const q=reconstruct(p,a);
 assert.equal(q.input.fixed[1][0].t,2.6);
 assert.equal(q.input.fixed[1][0].b,.4);
 assert.equal(q.input.fixed[1][0].panes,2);
 assert.equal(p.input.fixed[1][0].b,.3);
});

test('audit checks menu boundary and refuses fabricated fallback scores',async()=>{
 const {verify}=await import('../tools/hybrid/gf816/audit.mjs');
 const base={lux:200,garden:false,a:90};
 const result={ok:true,...base,garden:true};
 const baseAction={code:5,x:{delta:0,shift:0},result};
 const other={...baseAction,code:1000,result:{...result,lux:240}};
 const row={actions:[baseAction,other],oldCount:1,base};
 const old={pick:5,s:30,a:90,trace:[{code:5,reason:''}]};
 const run={...old,s:100,pick:1000,trace:[{code:1000,reason:''}]};
 verify(row,10,'old',old);
 verify(row,10,'graph',run);
 assert.throws(()=>verify(row,10,'old',run));
 assert.throws(()=>verify(row,10,'graph',{...run,s:80}));
 assert.throws(()=>verify(row,10,'graph',{...run,trace:[]}));
});

test('the same inward displacement on both storeys respects both room boundaries',async()=>{
 const {translation}=await import('../tools/hybrid/gf816/corner.mjs');
 assert.equal(translation([[.5,3],[.58,2.7]],[[.47,2],[.52,2.6]]),.1);
 assert.equal(translation([[.5,3],[.58,2.65]],[[.47,2],[.52,2.6]]),null);
 assert.equal(translation([[.5,3],[.58,2.7]],[[.77,3.01],[.73,2.76]]),-.1);
});

test('replay accounts for signed zero lost by JSON without accepting different edits',async()=>{
 const {previewForAudit}=await import('../tools/hybrid/gf816/audit.mjs');
 assert.deepEqual(previewForAudit({project:{},x:{down:-0,dw:5}}),{x:{down:0,dw:5}});
 assert.equal(previewForAudit({x:{down:-5}}).x.down,-5);
 assert.throws(()=>previewForAudit({x:{down:NaN}}));
});
