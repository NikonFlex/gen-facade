// Use the historical hash in a separate process: its imports install GF8.24 loader hooks.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {outline} from '../gf825/run.mjs';

const read=path=>JSON.parse(readFileSync(path));
const root='outputs/gf9/';
const train=['gf825/series','gf826/series','gf829/series','gf833'];
const test=['701000','711000','721000'].map(x=>'gf9/'+x);
const split=process.argv[2];
assert(['train','test','reserve'].includes(split));
const seen=new Set(),items=[];
if(split!=='train'){
 for(const key of read('outputs/gf833/fit.json').train_keys)seen.add(key);
 for(const key of read('outputs/gf830/fit.json').train_keys)seen.add(key);
 for(const folder of ['gf830/test','gf831/old','gf832/old','gf833/test']){
  const {readdirSync}=await import('node:fs');
  for(const name of readdirSync('outputs/'+folder).filter(s=>s.endsWith('.json')))
   seen.add(read('outputs/'+folder+'/'+name).key);
 }
 for(const item of read(root+'train.json'))seen.add(item.key);
}
function consider(folder,i){
 const source='h'+String(i).padStart(2,'0');
 const dir='outputs/'+folder+'/source/houses/'+source;
 const key=outline(read(dir+'/plan.json').pts);
 if(seen.has(key))return;
 seen.add(key);
 const prefix=split!=='train'?folder.slice(4,7):folder.split('/')[0];
 items.push({id:prefix+'-'+source,source,dir,key});
}
if(split==='reserve')for(const item of read(root+'test.json'))seen.add(item.key);
const n={train:96,test:100,reserve:36}[split];
for(const folder of {train,test,reserve:test.slice(-1)}[split]){
 for(let i=1;i<=48&&items.length<n;i++)consider(folder,i);
}
if(split!=='reserve')assert.equal(items.length,n);
writeFileSync(root+split+'.json',JSON.stringify(items),{flag:'wx'});
console.log(split,items.length,seen.size);
