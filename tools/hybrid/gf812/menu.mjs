import assert from 'node:assert/strict';
import {mkdirSync,writeFileSync,renameSync} from 'node:fs';
import {isDeepStrictEqual} from 'node:util';
import {proposals,read} from '../gf88/scan.mjs';
import {root,sample} from '../gf810/run.mjs';
import {aligned,draw} from './render.mjs';

function collect(item){
 const {id,key,project,widths}=item;
 const menu=proposals(project,widths),samples=[];
 const {fixed,level}=project.input;
 for(const {code,result,issues} of read(root+'menu/'+id+'.json').actions){
  if(!menu.has(code)||!result?.ok)continue;
  const next=menu.get(code).input.fixed;
  for(const [w,xs] of fixed.entries()){
   if(isDeepStrictEqual(xs,next[w])||!aligned(xs,level).length)continue;
   const facade=draw(item,{wall:w+1,code});
   const broken=issues.some(v=>v.wall===w+1&&v.rule==='верх'&&v.before<1e-6&&v.after>=.099);
   assert.equal(broken,facade.samples.some(s=>Math.abs(s.rows[0].target[0]-s.rows[0].target[1])>=10));
   for(const s of facade.samples){
    s.rows[0].name='action'+code;
    samples.push(s);
   }
  }
 }
 return {id,key,samples,split:'menu'};
}

const [part,total]=process.argv.slice(2).map(Number);
const blocked=new Set(read('outputs/gf811/blind/key.json').map(v=>v.id));
const items=sample().filter(x=>/^(461|481|491)-/.test(x.id)&&!blocked.has(x.id));
const dir='outputs/gf812/menu/';
mkdirSync(dir,{recursive:true});
for(const [i,item] of items.entries()){
 if(i%total!==part)continue;
 const doc=collect(item);
 const path=dir+item.id+'.json';
 writeFileSync(path+'.tmp',JSON.stringify(doc));
 renameSync(path+'.tmp',path);
 console.log(doc.id,doc.samples.length);
}
