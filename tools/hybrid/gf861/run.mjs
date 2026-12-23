import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {existsSync, readFileSync, mkdirSync, writeFileSync, renameSync, readdirSync} from 'node:fs';
import {createInterface} from 'node:readline';
import {pathToFileURL} from 'node:url';
import {play} from './search.mjs';

const root='outputs/gf861';
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const digest=value=>createHash('sha256').update(value).digest('hex');
const folder='tools/hybrid/gf861';
function save(path,value){
 const bytes=JSON.stringify(value)+'\n';
 if(existsSync(path)){
  assert.equal(digest(readFileSync(path)),digest(bytes),path);
  return;
 }
 writeFileSync(path+'.part',bytes);
 renameSync(path+'.part',path);
}

function fingerprint(){
 const files=[root+'/panel.json',root+'/contours.json','docs/hybrid/gf861/protocol.md',
  'docs/hybrid/gf861/contract.md','tools/hybrid/gf6/qwen.py',
  ...['','engine/','agent/','analysis/'].flatMap(sub=>readdirSync(folder+'/'+sub)
   .filter(f=>/\.(mjs|py)$/.test(f)).map(f=>folder+'/'+sub+f))];
 return Object.fromEntries(files.sort().map(f=>[f,digest(readFileSync(f))]));
}

export function recorded(records){
 let pos=0;
 return async prompt=>{
  const r=records[pos++];
  assert.equal(r?.prompt,prompt,'Модель получила другой запрос');
  return r;
 };
}

function predictor(mode){
 const child=mode==='fifo'
  ?spawn('bash',['-c','exec 3<&0; cat <&3 > "$1/ask" & exec cat "$1/answer"','gf861',root+'/runtime'],
   {stdio:['pipe','pipe','inherit']})
  :spawn('python3',['-u','-m','tools.hybrid.gf861.agent.server'],{stdio:['pipe','pipe','inherit']});
 const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]();
 async function infer(prompt){
  child.stdin.write(JSON.stringify({prompt})+'\n');
  const timeout=setTimeout(()=>child.kill(),900000);
  try{
   const next=await lines.next();
   if(next.done)throw Error('Нет ответа Qwen');
   const r=JSON.parse(next.value);
   if(r.error)throw Error(r.error);
   return r;
  }finally{clearTimeout(timeout)}
 }
 return {infer,stop(){child.stdin.end();child.kill()}};
}

function journal(id,model){
 let pos=0;
 return async prompt=>{
  const file=root+'/predictions/'+id+'-'+String(++pos).padStart(2,'0')+'.json';
  if(existsSync(file))return recorded([read(file)])(prompt);
  assert.ok(model,'Не хватает записи модели '+file);
  const prediction=await model.infer(prompt);
  save(file,{prompt,...prediction});
  return prediction;
 };
}

async function run(mode){
 assert.ok(['fifo','live','replay','seal'].includes(mode));
 const lock=root+'/freeze.json';
 if(mode==='seal')return save(lock,fingerprint());
 assert.deepEqual(read(lock),fingerprint(),'Входы или метод изменились');
 const panel=read(root+'/panel.json');
 for(const dir of ['raw','predictions'])mkdirSync(root+'/'+dir,{recursive:true});
 const model=mode==='replay'?null:predictor(mode);
 try{
  for(const house of panel.houses){
   const file=root+'/raw/'+house.id+'.json';
   if(mode!=='replay'&&existsSync(file))continue;
   const start=Date.now();
   const doc=await play(house,panel.briefs,journal(house.id,model),console.log);
   const hash=digest(JSON.stringify(doc));
   save(file,doc);
   console.log(house.id,new Date().toISOString(),Date.now()-start,hash);
  }
 }finally{model?.stop()}
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await run(process.argv[2]);
