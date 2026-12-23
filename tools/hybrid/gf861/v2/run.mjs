import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {existsSync,readFileSync,mkdirSync,writeFileSync,renameSync,readdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {lib} from '../../gf88/scan.mjs';
import {graph} from './graph.mjs';
import {play} from './search.mjs';

const root='outputs/gf861-v2',src='tools/hybrid/gf861';
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const digest=value=>createHash('sha256').update(value).digest('hex');
function save(path,value){
 const bytes=JSON.stringify(value)+'\n';
 if(existsSync(path)){
  assert.equal(digest(readFileSync(path)),digest(bytes),path);
  return;
 }
 writeFileSync(path+'.part',bytes);
 renameSync(path+'.part',path);
}
function fingerprint(base){
 const files=[base+'/panel.json',base+'/contours.json',base+'/graphs.json',
  'docs/hybrid/gf861/protocol.md','docs/hybrid/gf861/v2/protocol.md','tools/hybrid/gf6/qwen.py',
  ...['','engine/','analysis/','v2/'].flatMap(sub=>readdirSync(src+'/'+sub)
   .filter(f=>/\.(mjs|py)$/.test(f)).map(f=>src+'/'+sub+f))];
 return Object.fromEntries(files.sort().map(f=>[f,digest(readFileSync(f))]));
}
function request(prompt){
 return new Promise((resolve,reject)=>{
  const child=spawn('python3',['-m','tools.hybrid.gf861.v2.teacher']);
  let stdout='',stderr='';
  child.stdout.setEncoding('utf8').on('data',s=>{stdout+=s});
  child.stderr.setEncoding('utf8').on('data',s=>{stderr+=s});
  child.on('error',reject);
  child.on('close',code=>{
   if(code!==0)return reject(Error(stderr.slice(-1200)));
   try{resolve(JSON.parse(stdout))}catch(e){reject(e)}
  });
  child.stdin.end(prompt);
 });
}
export function journal(base,id,mode){
 return async (brief,n,prompt)=>{
  const path=base+'/predictions/'+[id,brief,n].join('-')+'.json';
  if(!existsSync(path)){
   assert.equal(mode,'live',path);
   const start=Date.now(),answer=await request(prompt);
   save(path,{prompt,...answer,seconds:(Date.now()-start)/1000});
   console.log(new Date().toISOString(),id,brief,n,answer.usage.output_tokens);
  }
  const record=read(path);
  assert.equal(digest(record.prompt),digest(prompt),path);
  return record.text;
 };
}
async function run(mode,base,workers){
 assert.ok(['graphs','seal','live','replay','check'].includes(mode));
 const panel=read(base+'/panel.json'),lock=base+'/freeze.json';
 const file=base+'/graphs.json';
 if(mode==='graphs')return save(file,Object.fromEntries(panel.houses.map(h=>[h.id,graph(lib,h)])));
 if(mode==='seal')return save(lock,fingerprint(base));
 assert.deepEqual(read(lock),fingerprint(base),'Frozen inputs changed');
 if(mode==='check')return;
 for(const d of ['predictions','raw'])mkdirSync(base+'/'+d,{recursive:true});
 const graphs=read(file),queue=panel.houses.slice();
 async function work(){
  while(queue.length){
   const h=queue.shift(),path=base+'/raw/'+h.id+'.json';
   if(mode==='live'&&existsSync(path))continue;
   const doc=await play(h,graphs[h.id],panel.briefs,journal(base,h.id,mode));
   save(path,doc);
   console.log(h.id,digest(readFileSync(path)));
  }
 }
 assert.ok(Number.isInteger(workers)&&workers>=1&&workers<=4);
 const results=await Promise.allSettled(Array.from({length:workers},work));
 for(const r of results)if(r.status==='rejected')throw r.reason;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)
 await run(process.argv[2],process.argv[3]==='train'?root+'/train':root,Number(process.argv[4]??1));
