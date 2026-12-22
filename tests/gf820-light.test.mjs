import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnose} from '../tools/hybrid/fresh/arch34/facadeStudy.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {panel} from '../tools/hybrid/gf819/scan.mjs';
import {decorBoxes,roomLight} from '../tools/hybrid/gf820/light.mjs';

test('each supported ornament uses its own extrusion in wall coordinates',()=>{
 const wall={start:[5,2],end:[5,7],length:5};
 const piece={wall:0,points:[[1,2],[3,2],[2,3]],z:.5,depth:1};
 const parts=[39,40,45,47,54,38].map(id=>({...piece,id}));
 const boxes=decorBoxes({walls:[wall],decor:{parts}});
 assert.equal(boxes.length,5);
 for(const box of boxes){
  assert.deepEqual(box.center,[6,2.5,-4]);
  assert.deepEqual(box.size,[2,1,1]);
  assert.equal(box.angle,Math.PI/2);
 }
});

test('same as diagnose without extra boxes, actual house reacts to a deep shade',()=>{
 const {project,house:{plan}}=panel('train')[0];
 const h=generate(lib,structuredClone(project.input));
 const expected=diagnose(h,plan,new Map()).floors.flatMap(f=>f.lights??[]);
 const baseline=Object.fromEntries(expected.map(room=>[room.id,room.lux]));
 assert.deepEqual(decorBoxes(h),[]);
 const platforms=structuredClone(h.platforms);
 assert.deepEqual(roomLight(h,plan),baseline);
 const {u,width,t}=h.walls[0].openings[0];
 const l=u-width/2,r=u+width/2;
 const piece={wall:0,id:39,z:0,depth:1.5,points:[[l,t],[r,t],[r,t+.1],[l,t+.1]]};
 const shaded={...h,decor:{...h.decor,parts:[...h.decor.parts,piece]}};
 const measured=roomLight(shaded,plan);
 assert(measured['1-1']<baseline['1-1']);
 for(const id of Object.keys(baseline))assert(measured[id]<=baseline[id]);
 assert.deepEqual(roomLight(h,plan),baseline);
 assert.deepEqual(h.platforms,platforms);
});
