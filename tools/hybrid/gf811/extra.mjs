import assert from 'node:assert/strict';
import {createInterface} from 'node:readline';
import {generate} from '../fresh/synth/core.mjs';
import {createContext} from '../gf8/engine.mjs';
import {evaluate,lib} from '../gf88/scan.mjs';
import {coordinates,reporter} from '../gf89/detail.mjs';
import {screen} from '../gf810/menu.mjs';
import {sample} from '../gf810/run.mjs';
import {fresh} from './worker.mjs';
import {menu} from './menu.mjs';
import {decorFlags} from './decor.mjs';

const items=[...fresh(),...sample()];
let active,options,before,ctx,notes;
for await(const line of createInterface({input:process.stdin})){
 const {id,code,coords,base}=JSON.parse(line);
 if(active!==id){
  const item=items.find(x=>x.id===id);
  active=id;
  options=menu(item).options;
  before=generate(lib,structuredClone(item.project.input));
  ctx=createContext(lib,item.house);
  notes=reporter(item.project);
 }
 assert.equal(ctx.base.hash,base);
 const choice=options.get(code);
 assert.ok(choice.modes.includes('linked')&&!choice.issues.length);
 assert.deepEqual(coordinates(choice.project),coords);
 const r=notes(choice.project,evaluate(ctx,choice.project));
 const flags=[];
 if(r.ok){
  const h=generate(lib,structuredClone(choice.project.input));
  assert.deepEqual(screen(before,{input:{fixed:h.walls.map(w=>w.openings)}}),[]);
  flags.push(...decorFlags(before,h));
 }
 console.log(JSON.stringify([r,flags]));
}
