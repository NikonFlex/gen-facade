import '../gf826/install.mjs';
import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';

// Keep frozen experiments unchanged on disk. Refuse unexpected revisions.
function replace(s,from,to,n=1){
 assert.equal(s.split(from).length,n+1,'GF8.27: '+from);
 return s.replaceAll(from,()=>to);
}

// Reconstruct the old free spans using the original centre for asymmetric expansion.
// These two occurrences belong to GF8.24 spacing and GF8.26 pilasters.
export function patchWall(s){
 return replace(s,'cuts.push([outer.u-width/2-gap,outer.u+width/2+gap,outer.b-gap,outer.t+gap]);',
  `const center=h.c.gf824.original?.find(e=>e[0]===w.index&&e[1]===i)?.[3]??outer.u;
  cuts.push([center-width/2-gap,center+width/2+gap,outer.b-gap,outer.t+gap]);`,2);
}

function patchStep(s){
 const head="import {halfProject,checkHalf} from '../gf827/step.mjs';\n";
 let v=replace(s,'export function projectFor(before,{changes,repair}){',
  'export function projectFor(before,row){if(row.cm===5)return halfProject(before,row);const {changes,repair}=row;');
 v=replace(v,'checkChanges(ctx.project,{...p,input},living,row);',
  '(row.cm===5?checkHalf:checkChanges)(ctx.project,{...p,input},living,row);');
 return head+replace(v,'widthGain(before,h,living),100','widthGain(before,h,living),row.cm===5?50:100');
}

const patches=new Map([
 ['fresh/synth/wall21.mjs',patchWall],
 ['gf823/catalogue.mjs',s=>s+'\nexport {buildGroups};\n'],
 ['gf825/features.mjs?half',s=>replace(s,'const DELTA = 0.1;','const DELTA = 0.05;')],
 ['gf825/run.mjs',patchStep]
].map(([path,fn])=>[new URL('../'+path,import.meta.url).href,fn]));
registerHooks({load(url,ctx,next){
 const module=next(url,ctx),patch=patches.get(url);
 return patch ? {...module,source:patch(Buffer.from(module.source).toString())} : module;
}});
