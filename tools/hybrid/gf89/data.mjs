import assert from 'node:assert/strict';
import {mkdirSync} from 'node:fs';
import {save} from '../gf82/run.mjs';
import {dataset,proposals,preview,read,root as old} from '../gf88/scan.mjs';
import {coordinates,reporter} from './detail.mjs';
import {reserve,root} from './scan.mjs';

const rows=process.argv.includes('--reserve')?reserve():dataset(true);
mkdirSync(root+'rows',{recursive:true});
for(const {id,key,project,widths,split} of rows){
 const dir=split==='reserve'?root+'holdout/':old+(split==='extra'?'extra/':'rows/');
 const row=read(dir+id+'.json');
 assert.deepEqual([row.id,row.key,row.split],[id,key,split]);
 const notes=reporter(project),menu=proposals(project,widths);
 assert.deepEqual(row.actions.map(a=>a.code),[...menu.keys()]);
 for(const a of row.actions){
  const p=menu.get(a.code);
  assert.deepEqual(a.x,JSON.parse(JSON.stringify(preview(project,p,widths,a.code))));
  a.x.coords=coordinates(p);
  a.result=notes(p,a.result);
 }
 save(root+'rows/'+id+'.json',row);
}
console.log('Verified',rows.length);
