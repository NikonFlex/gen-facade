import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {lib,read} from '../gf88/scan.mjs';
import {blank} from '../gf10/layout.mjs';
import {save} from '../gf10/scan.mjs';
import {menus,sceneFor} from './menu.mjs';
import {measure} from './measure.mjs';
import {book,root} from './scan.mjs';

export function reserve(){
 const used=['gf10','gf11'].flatMap(s=>Object.values(read('outputs/'+s+'/panel.json')).flat());
 const ids=new Set(used.map(p=>p.id));
 const pick=prefix=>read(prefix+'test.json').filter(p=>!ids.has(p.id));
 const groups={level_main:pick('outputs/gf91/'),level_repeat:pick('outputs/gf91/confirm/outputs/gf91/')};
 for(const values of Object.values(groups))assert.equal(values.length,24);
 const all=[...used,...Object.values(groups).flat()];
 for(const k of ['id','key'])assert.equal(new Set(all.map(p=>p[k])).size,all.length);
 return groups;
}

export function levelled(fixed,level){
 const base=o=>Math.floor((o.b+1e-7)/level)*level;
 const copy=structuredClone(fixed);
 const windows=copy.flat().filter(o=>o.kind==='window');
 const top=Math.max(2.4,...windows.map(o=>o.t-base(o)));
 for(const o of windows)o.t=Math.round((base(o)+top)*20)/20;
 return copy;
}

export function levelCase(item){
 const {input}=read(item.dir+'/project.json');
 const control=menus(lib,blank(input)).design;
 const design=control.map(o=>({...o,fixed:levelled(o.fixed,input.level)}));
 const scene=sceneFor(input,read(item.dir+'/plan.json'));
 const {groups,options}=book({control,design},input.fixed);
 assert.equal(groups.control.length,groups.design.length);
 for(const o of options)o.result=measure(lib,scene,o.fixed);
 return {...item,scene,groups,options};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split,part='0',total='1']=process.argv.slice(2);
 if(split==='select')save(root+'reserve.json',reserve());
 else{
  const items=read(root+'reserve.json')[split];
  mkdirSync(root+split,{recursive:true});
  for(const [i,item] of items.entries()){
   const file=root+split+'/'+item.id+'.json';
   if(i%+total!==+part||existsSync(file))continue;
   const start=Date.now(),doc=levelCase(item);
   save(file,doc);
   console.log(item.id,Date.now()-start,doc.options.length,doc.options.filter(o=>o.result.ok).length);
  }
 }
}
