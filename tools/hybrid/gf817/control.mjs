import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {loadHouse} from '../gf5/measure.mjs';
import {save} from '../gf82/run.mjs';
import {dataset} from '../gf88/scan.mjs';
import {reserve} from '../gf89/scan.mjs';
import {series} from '../gf813/render.mjs';
import {items,selectFresh} from '../gf815/scan.mjs';
import {fresh,scan} from '../gf816/scan.mjs';

export const root='outputs/gf817/';
function seriesOf(prefix,path){
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:path+'series/source/houses/'+id});
  const pts=house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6)));
  const widths=pts.map(([x,y],j)=>{
   const [u,v]=pts[(j+1)%pts.length];
   return Math.hypot(u-x,v-y);
  });
  return {id:prefix+'-'+id,split:'test',house,project:house.project,key:JSON.stringify(pts),widths};
 });
}

export function homes(mode){
 if(mode==='diagnosis')return fresh();
 assert.equal(mode,'test');
 const seen=new Set([dataset(true),reserve(),series(501),series(511),seriesOf(521,'outputs/gf814/'),
  items('test'),fresh()].flat().map(x=>x.key));
 const batch=selectFresh(seriesOf(551,root),seen);
 assert.equal(batch.length,48);
 return batch;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part=0,total=1]=process.argv.slice(2);
 mkdirSync(root+'prior',{recursive:true});
 for(const [i,item] of homes('test').entries()){
  if(i%+total!==+part)continue;
  save(root+'prior/'+item.id+'.json',scan(item));
  console.log(item.id);
 }
}
