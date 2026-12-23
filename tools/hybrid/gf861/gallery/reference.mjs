import assert from 'node:assert/strict';
import {copyFileSync,mkdirSync,readdirSync,readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {UI_LABELS} from './labels.mjs';

// This archive is packaged only after search. No references enter panel, prompts or metrics.
const root=process.env.GF861_REFERENCES || '/root/dev/gen-facade-30/tmp/gf37/ready/source/houses';
const read=file=>JSON.parse(readFileSync(file,'utf8'));

export function verifyCodes(houses,codes){
 const actual=new Set(houses.flatMap(h=>h.applied));
 assert.deepEqual(actual,new Set(codes),'Коды карточек не совпадают с GF37');
}

export function referenceData(){
 const {parts}=read('docs/hybrid/gf37/final-results.json');
 const codes=Object.keys({...parts.train.details,...parts.val.details}).map(Number);
 const houses=readdirSync(root).sort().map(id=>{
  assert.match(id,/^h\d{2}$/);
  const {style,applied}=read(join(root,id,'card.json'));
  const project=read(join(root,id,'project.json'));
  return {id,style,applied,project};
 });
 verifyCodes(houses,codes);
 return {houses,codes,labels:UI_LABELS};
}

export function packageReferences(dir){
 const data=referenceData();
 mkdirSync(join(dir,'reference'),{recursive:true});
 for(const h of data.houses){
  copyFileSync(join(root,h.id,'sheet.svg'),join(dir,'reference',h.id+'.svg'));
 }
 writeFileSync(join(dir,'reference','examples.js'),'globalThis.GF37 = '+JSON.stringify(data)+';\n');
}
