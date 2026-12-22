import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {applyAction,ACTIONS} from '../gf8/actions.mjs';
import {save} from '../gf82/run.mjs';
import {lib,read,dataset} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {series} from '../gf813/render.mjs';
import {raster} from '../gf815/eyes.mjs';
import {items} from '../gf815/scan.mjs';
import {fresh} from '../gf816/scan.mjs';
import {homes} from '../gf817/control.mjs';
import {dir} from '../gf817/confirm.mjs';
import {root} from './scan.mjs';
import {openings} from './views.mjs';

export function withoutBoxes(h){
 return {...h,decor:{...h.decor,parts:h.decor.parts.filter(d=>d.id!==54)}};
}

function views(item,paired){
 const {id,key,project}=item;
 const p=paired&&!project.input.decor?.forbid?.includes(54)?
  applyAction(project,ACTIONS.find(a=>a.code===54)):project;
 const h=generate(lib,structuredClone(p.input)),without=withoutBoxes(h);
 const walls=h.walls.flatMap(({length},i)=>{
  const boxes=openings(h,i);
  if(!boxes.length||paired&&!boxes.some(b=>b.yes))return [];
  const box=[40+Math.ceil(length*40),40+Math.ceil(h.c.level*h.c.floors*40)];
  const image=raster(h,i,box);
  if(!paired)return [{image,boxes}];
  const plain=raster(without,i,box);
  assert.notEqual(image,plain);
  const target=boxes.filter(b=>b.yes);
  return [{image,boxes:target},{image:plain,boxes:target.map(b=>({...b,yes:false}))}];
 });
 return {id,key,walls};
}

function batch(folder){
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const path=folder+'series/source/houses/'+id+'/';
  const key=JSON.stringify(read(path+'plan.json').pts.map(p=>p.map(x=>+x.toFixed(6))));
  return {id:'571-'+id,key,project:read(path+'project.json')};
 });
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const prior=[dataset(true),reserve(),series(501),series(511),batch('outputs/gf814/'),
  items('test'),fresh(),homes('test'),batch(dir),read(root+'eval-views.json')].flat();
 const seen=new Set(prior.map(d=>d.key));
 const reserveSet=batch(root).filter(d=>{
  if(seen.has(d.key))return false;
  seen.add(d.key);
  return true;
 });
 save(root+'paired.json',homes('test').map(item=>views(item,true)));
 save(root+'reserve.json',reserveSet.map(item=>views(item,false)));
}
