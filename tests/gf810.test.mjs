import test from 'node:test';
import assert from 'node:assert/strict';
import {compareWall,groups} from '../tools/hybrid/gf810/composition.mjs';

const win=(u,b=.8,width=1)=>({kind:'window',u,b,t:b+1.6,width,panes:2});
const wall={length:10,top:[[0,3],[10,3]]};
const row=[win(2),win(5),win(8)];
const check=(a,b,w=wall)=>compareWall(a,b,w,{level:3,floors:2,tolerance:.01});
test('Stationary centres do not protect the rhythm of piers or the mirror pair',()=>{
 const next=structuredClone(row);
 next[0].width+=.2;
 const issues=check(row,next).map(x=>x.rule);
 assert.ok(issues.includes('простенки')&&issues.includes('симметрия')&&issues.includes('ширина'));
 assert.ok(!issues.includes('шаг осей'));
 assert.deepEqual(check(row,row.map(o=>({...o,width:1.2}))),[]);
});
test('Stacked windows, floor lines and incomplete original symmetry',()=>{
 const stack=[...row,...row.map(o=>win(o.u,3.8))];
 const next=structuredClone(stack);
 next[3].u+=.05;
 next[3].t+=.1;
 next[3].b+=.05;
 const rules=check(stack,next).map(x=>x.rule);
 for(const name of ['вертикаль','верх','низ','шаг осей'])assert.ok(rules.includes(name),name);
 const asymmetric=[win(1),win(4),win(8)];
 assert.deepEqual(check(asymmetric,asymmetric),[]);
 assert.deepEqual(groups(stack,3,.01),[[0,1,2,3,4,5]]);
});
test('Entry and actual gable axis are guarded independently from wall centre',()=>{
 const xs=[win(1),win(5),{...win(3),kind:'entry'}];
 const ys=structuredClone(xs);
 ys[1].width+=.1;
 const issues=check(xs,ys,{...wall,top:[[0,3],[3,5],[10,3]]});
 for(const axis of ['вход','фронтон'])assert.ok(issues.some(x=>x.axis===axis&&x.rule==='симметрия'));
});
import {candidates,choose} from '../tools/hybrid/gf810/search.mjs';
test('The linked alternative opens the short pier symmetrically and keeps both floors',()=>{
 const line=[win(2,.8,.85),win(3.4,.8,.85),win(2,3.8,.85),win(3.4,3.8,.85)];
 const p={input:{level:3,fixed:[line],rooms:[1,2].map(floor=>({wall:0,from:0,to:6,use:'living',floor}))},yard:{}};
 const list=candidates(p,.01);
 const picked=list.find(v=>v.kind==='spread'&&v.dw===.1&&v.up===0);
 assert.deepEqual(picked.project.input.fixed[0].map(o=>o.u),[1.95,3.45,1.95,3.45]);
 assert.equal(line[0].u,2);
 assert.equal(new Set(list.map(v=>JSON.stringify(v.project))).size,list.length);
});
test('A regressed wall cannot be bought with more light or a higher average',()=>{
 const base={ok:true,lux:200,garden:false,a:85,flags:[true,false]};
 const bad={...base,garden:true,lux:250,a:100};
 const fallback={...base,garden:true};
 const rows=[{result:base,issues:[],edit:0},{result:bad,issues:[{wall:2}],edit:.1},
  {result:{...bad,flags:[false,true]},issues:[],edit:.1},{result:fallback,issues:[],edit:0}];
 assert.equal(choose(rows,10).index,3);
 assert.equal(choose(rows.slice(0,3),10).index,0);
});
