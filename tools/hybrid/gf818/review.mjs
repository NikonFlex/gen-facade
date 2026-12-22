import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {dir} from '../gf817/confirm.mjs';
import {root} from './scan.mjs';

export const localOnly=(before,after)=>after.every(room=>before.includes(room));
export function checkFront({area,main}){
 assert(area>0&&Number.isFinite(main));
 return {main,area,visible:main>1e-6,fraction:main/area};
}

function scope(file,folder){
 const {jobs}=read(root+file+'.json');
 const counts={opportunities:0,local:0,livingOnly:0,newRooms:0,reversed:0};
 for(const {id,methods,available} of jobs){
  const doc=read(folder+'rows/'+id+'.json');
  const get=code=>doc.actions.find(a=>a.code===code);
  const a=methods.stop,b=methods.focused;
  const flags=code=>code?get(code).result.flags:doc.base.flags;
  if(flags(b.pick).some((v,i)=>v===false&&flags(a.pick)[i]!==false))counts.reversed++;
  if(!localOnly(a.outside,b.outside))counts.newRooms++;
  if(!available.length)continue;
  counts.opportunities++;
  if(available.some(c=>localOnly(a.outside,get(c).outside)))counts.local++;
  if(available.some(c=>!get(c).outside.length))counts.livingOnly++;
 }
 return counts;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const fronts={};
 for(const {id,winner:w} of read(root+'style.json')){
  if(!w)continue;
  const h=generate(lib,structuredClone(w.project.input));
  assert(h.walls[w.wall].openings.some(o=>o.kind==='entry'));
  fronts[id]=checkFront(h.metrics.finishes.walls[w.wall].visible);
 }
 const result={fronts,diagnosis:scope('diagnosis',dir),test:scope('test',root)};
 save(root+'review.json',result);
 console.log(result);
}
