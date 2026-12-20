import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {strict as assert} from 'node:assert';
import {schedule,result} from './d36_pairs.mjs';

function checkResponse(p,r){
 for(const [key,value] of Object.entries(p))assert.equal(r[key],value,key);
 assert.ok(Array.isArray(r.views)&&r.views.length>0&&r.views.length<=7);
 assert.ok(r.views.every(i=>Number.isInteger(i)&&((i>=0&&i<6)||(i===7&&p.factor==='row'))));
 assert.ok(Number.isSafeInteger(r.ms)&&r.ms>=0);
 assert.equal(new Set(r.views).size,r.views.length);
 assert.equal(result(p,r.code),r.selection);
}
function tally(groups,role,p,r){
 checkResponse(p,r);
 const [left,right]=[p.a,p.b].sort();
 const meta={role,home:p.home,factor:p.factor,gray:Number(p.white),left,right};
 const key=JSON.stringify(meta);
 if(!groups.has(key))groups.set(key,{...meta,first:0,second:0,tie:0,reject:0,skip:0});
 const code=r.selection===null?r.code:r.selection===left?'first':'second';
 groups.get(key)[code]++;
}
export function summary(data){
 const seeds=new Set(),groups=new Map();
 for(const x of data){
  assert.equal(x.study,'D36-v1');
  assert.ok(['pro','lay','other'].includes(x.role));
  assert.equal(x.seed,x.seed>>>0);
  assert.ok(!seeds.has(x.seed),'повтор файла или номера сеанса');
  seeds.add(x.seed);
  const items=schedule(x.seed);
  assert.equal(x.responses.length,items.length);
  items.forEach((p,i)=>tally(groups,x.role,p,x.responses[i]));
 }
 return [...groups.values()];
}
export function audit({role,seed,responses}){
 const count=code=>responses.filter(r=>r.code===code).length;
 return {seed,role,a:count('a'),b:count('b'),singleView:responses.filter(r=>r.views.length===1).length,
  ms:responses.reduce((n,r)=>n+r.ms,0)};
}
function summarizeFiles(files){
 const sessions=files.map(f=>JSON.parse(readFileSync(f,'utf8')));
 const rows=summary(sessions);
 for(const session of sessions)console.error(JSON.stringify(audit(session)));
 if(rows.length){
  console.log(Object.keys(rows[0]).join('\t'));
  for(const r of rows)console.log(Object.values(r).join('\t'));
 }else console.log('Нет ответов');
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)
 summarizeFiles(process.argv.slice(2));
