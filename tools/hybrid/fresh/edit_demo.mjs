// Обособленный разбор известных решений. Цели и пути не попадают в workshop/.
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {solution} from './edit_steps.mjs';
import {capture,restore} from './workshop_file.mjs';
const hash=u=>createHash('sha256').update(u).digest('hex');
const read=f=>JSON.parse(readFileSync(f));
const dir='tmp/hybrid/fresh/viewer/';
const plans=readFileSync(dir+'../edits/plans.jsonl');
assert.equal(hash(plans),read('docs/hybrid/edit-replay.json').plans.sha256);
const all=read(dir+'workshop/projects.json');
const deck={};
let checks=0;
for(const line of String(plans).trim().split('\n')){
 const {key,inputs,aims,trials}=JSON.parse(line);
 if(!Object.hasOwn(all,key))continue;
 const bytes=readFileSync(dir+'workshop/'+key+'-given.json');
 const {author,url}=all[key];
 assert.equal(hash(bytes),all[key].hash.given);
 assert.deepEqual(inputs,JSON.parse(bytes));
 deck[key]={hash:hash(bytes),aims,trials};
 for(const spec of trials){
  const options={mode:'given',step:3,width:1.2,rule:spec.rule};
  const source={key,hash:hash(bytes),options,author,url};
  for(let k=0;k<=Math.max(...Object.keys(spec.points));k++)for(const prefix of [false,true]){
   const {record}=solution({source,rows:inputs},deck[key],spec,k,prefix);
   const doc=capture(source,inputs,record);
   assert.deepEqual(restore(source,inputs,JSON.parse(JSON.stringify(doc))),record);
   checks++;
  }
 }
}
assert.deepEqual(Object.keys(deck).sort(),Object.keys(all).sort());
const encoded=JSON.stringify(deck);
writeFileSync(dir+'edit-steps.json',encoded);
console.log({checks,sha256:hash(encoded)});
