import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {raster} from '../gf815/eyes.mjs';
import {homes} from '../gf817/control.mjs';
import {confirmHomes} from '../gf817/confirm.mjs';
import {holdout,root} from './scan.mjs';

export function openings(h,wall){
 const parts=h.decor.parts.filter(d=>d.wall===wall&&d.id===54);
 return h.walls[wall].openings.flatMap(({kind,u,b,width},i)=>
  kind==='window'?[{u,b,width,yes:parts.some(d=>d.opening===i)}]:[]);
}

function views({project,id,key}){
 const h=generate(lib,structuredClone(project.input));
 const walls=h.walls.flatMap(({length},i)=>{
  const boxes=openings(h,i);
  if(!boxes.length)return [];
  const box=[40+Math.ceil(length*40),40+Math.ceil(h.c.level*h.c.floors*40)];
  return [{boxes,image:raster(h,i,box)}];
 });
 return {id,key,walls};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 for(const [name,batch] of [['train',homes('test')],['diag',confirmHomes()],['eval',holdout()]])
  save(root+name+'-views.json',batch.map(views));
 const edits=read(root+'style.json').filter(row=>row.winner).map(({id,winner})=>{
  const h=generate(lib,structuredClone(winner.project.input));
  return {id,boxes:openings(h,winner.wall),images:winner.frames.slice(1)};
 });
 save(root+'edits.json',edits);
}
