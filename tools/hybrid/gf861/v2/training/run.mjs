import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {existsSync,readFileSync,mkdirSync,writeFileSync,renameSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {lib} from '../../../gf88/scan.mjs';
import {journal} from '../run.mjs';
import {graph} from '../graph.mjs';
import {play} from '../search.mjs';

const root='outputs/gf861-v2',base=root+'/distill';
const read=p=>JSON.parse(readFileSync(p));
const digest=path=>createHash('sha256').update(readFileSync(path)).digest('hex');
export function guard(h,contours){
 assert.match(h.id,/^u\d\d$/);
 const match=contours.audit[h.id]?.strict_vs_tests;
 assert.equal(match?.near,false);
 assert.equal(match?.coarse,false);
 assert.ok(match.distance>.05+1e-12);
}
function freeze(path,value){
 if(existsSync(path))return assert.deepEqual(read(path),value);
 writeFileSync(path+'.part',JSON.stringify(value)+'\n');
 renameSync(path+'.part',path);
}
async function run(mode){
 assert.ok(['seal','live','replay'].includes(mode));
 const panel=read(base+'/panel.json'),contours=read(base+'/contours.json');
 for(const h of panel.houses)guard(h,contours);
 const graphFile=base+'/graphs.json';
 if(mode==='seal')freeze(graphFile,Object.fromEntries(panel.houses.map(h=>[h.id,graph(lib,h)])));
 const inputs=[base+'/panel.json',base+'/contours.json',graphFile,
  ...['run.mjs','propose.mjs','select.py'].map(f=>'tools/hybrid/gf861/v2/training/'+f)];
 const controls=read(root+'/freeze.json');
 for(const [path,hash] of Object.entries(controls))assert.equal(digest(path),hash,path);
 const lock={...controls,...Object.fromEntries(inputs.map(p=>[p,digest(p)]))};
 if(mode==='seal')return freeze(base+'/freeze.json',lock);
 assert.deepEqual(read(base+'/freeze.json'),lock);
 const maps=read(graphFile);
 for(const dir of ['raw','predictions'])mkdirSync(base+'/'+dir,{recursive:true});
 for(const h of panel.houses){
  const path=base+'/raw/'+h.id+'.json';
  if(mode==='live'&&existsSync(path))continue;
  const doc=await play(h,maps[h.id],panel.briefs,journal(base,h.id,mode));
  freeze(path,JSON.parse(JSON.stringify(doc)));
  console.log(h.id,digest(path));
 }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await run(process.argv[2]);
