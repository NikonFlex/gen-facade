import test from 'node:test';
import assert from 'node:assert/strict';
import {projectFor,orders,menu,control,axes} from '../tools/hybrid/gf827/run.mjs';
const {checkGrid}=await import('../tools/hybrid/fresh/arch37/catalogue.mjs');
const {patchWall}=await import('../tools/hybrid/gf827/install.mjs');

test('partial step holds one edge on the grid, remembers axis and disallows zero shift',()=>{
 const win={kind:'window',u:1,width:1,b:1,t:2};
 const p={input:{fixed:[[win]]}};
 const choice={cm:5,changes:[[0,0]],shifts:[1],repair:{walls:[0]}};
 const result=projectFor(p,choice);
 assert.deepEqual(result.input.fixed[0][0],{...win,u:1.025,width:1.05});
 assert.deepEqual(result.input.gf824.original,[[0,0,1,1]]);
 assert.equal(p.input.fixed[0][0].width,1);
 checkGrid(result.input.fixed);
 assert.throws(()=>checkGrid([[{...win,width:1.05}]]));
 assert.throws(()=>projectFor(p,{...choice,shifts:[0]}));
 assert.throws(()=>projectFor(p,{...choice,changes:[[0,0],[0,0]],shifts:[1,1]}));
 assert.throws(()=>patchWall('wrong source'));
});
test('opposite directions for mirror windows, same direction on common axes',()=>{
 assert.deepEqual(axes([1,4,1],5),[[1,-1,1],[-1,1,-1],[-1,-1,-1],[1,1,1]]);
 assert.equal(axes([1,1],5).length,2);
});
test('order by cm, extra, score, index independent of outcomes',()=>{
 const rows=[[5,0,20],[10,2,70],[10,0,4],[10,0,3]].map(([cm,extra,rule])=>({cm,extra,rule}));
 assert.deepEqual(orders({rows},[10,9,7,8]),{net:[3,2,1,0],rule:[2,3,1,0]});
 assert.throws(()=>orders({rows},[1,2,3,Infinity]));
});
test('known house preserves frozen full menu and generates only valid step values',()=>{
 const item=control()[0],d=menu(item);
 assert(d.rows.some(r=>r.cm===10));
 assert(d.rows.some(r=>r.cm===5));
 for(const r of d.rows){
  checkGrid(projectFor(item.project,r).input.fixed);
  assert(!('ok' in r));
  assert.equal(Object.keys(r.features).length,35);
 }
});
