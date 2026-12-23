import {read,save,measure,menu,enrich,disjoint,training,panel as previous} from '../gf829/data.mjs';
import {DECOR_REASON} from '../gf829/metrics.mjs';
import {verifyMenu} from '../gf829/run.mjs';
import assert from 'node:assert/strict';
import {existsSync,mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

// The engine hooks must be registered before loading any transitive dependency of GF8.25.
const {loadHouse}=await import('../gf5/measure.mjs');
const {outline}=await import('../gf825/run.mjs');
export {read,measure,menu,enrich};
export const root='outputs/gf830/';
export const methods=['static','rule','blind','feedback'];
const categories=['decor','light','privacy','geometry','other'];

export function panel(){
 const items=[651,661].flatMap(series=>Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:root+series+'/source/houses/'+id});
  return {id:series+'-'+id,key:outline(house.plan.pts),house,project:house.project};
 }));
 disjoint(training().concat(previous()),items);
 return items;
}

export function category(reason){
 assert(typeof reason==='string'&&reason.trim());
 if(reason===DECOR_REASON)return 'decor';
 if(/свет|тен[ьи]/i.test(reason))return 'light';
 if(/обзор|лучи|приват/i.test(reason))return 'privacy';
 return /геометр/i.test(reason)?'geometry':'other';
}

function key(row,kind){
 if(kind==='other')return '';
 if(kind!=='decor')return JSON.stringify(row.changes);
 const r=row.repair;
 return [r?.fold,r?.boards,r?.spacing,r?.link?.shade,r?.link?.pilaster].map(Boolean).join();
}

function best(rest,logits,n){
 assert(logits.length===n&&logits.every(Number.isFinite));
 return rest.reduce((i,j)=>i<0||logits[j]>logits[i]?j:i,-1);
}

// Precommit a decision for every possible message before evaluating any edits.
export function plan(rows,scores){
 verifyMenu({rows});
 for(const r of rows)assert(Number.isInteger(r.extra)&&r.extra>=0&&Number.isFinite(r.rule));
 const [first=-1,...rest]=rows.map((_,i)=>i).sort((a,b)=>
  rows[a].extra-rows[b].extra||rows[b].rule-rows[a].rule||a-b);
 assert.equal(first,scores.first);
 const second={};
 for(const k of categories){
  const next=rest[0]??-1;
  second[k]={static:next,rule:rest.find(i=>key(rows[i],k)!==key(rows[first],k))??next,
   blind:best(rest,scores.blind,rows.length),feedback:best(rest,scores.feedback[k],rows.length)};
 }
 return {first,second};
}

export function trace(order,first){
 if(order.first<0)assert.equal(first,undefined);
 else assert.equal(typeof first.ok,'boolean');
 if(first&&!first.ok)return order.second[category(first.reason)];
 return Object.fromEntries(methods.map(m=>[m,-1]));
}

function main(){
 const [step,part='0',count='1']=process.argv.slice(2);
 assert(['menu','order','test'].includes(step));
 assert(Number.isInteger(+count)&&Number.isInteger(+part)&&+part>=0&&+part<+count);
 const items=panel(),dest=root+step+'/',path=root+'order.json';
 if(step!=='test')assert(!existsSync(path)&&!existsSync(root+'test'));
 if(step!=='order')mkdirSync(dest,{recursive:true});
 const scores=step==='menu'?null:read(root+'scores.json');
 const orders=step==='test'?read(path):{};
 if(scores)assert.deepEqual(Object.keys(scores).sort(),items.map(i=>i.id));
 for(const [i,item] of items.entries()){
  if(step!=='order'&&i%+count!==+part)continue;
  const file=dest+item.id+'.json';
  assert(!existsSync(file));
  const doc=enrich(item,menu(item));
  verifyMenu(doc);
  if(step==='menu')save(file,doc);
  else{
   assert.deepEqual(doc,read(root+'menu/'+item.id+'.json'));
   const choice=plan(doc.rows,scores[item.id]);
   if(step==='order')orders[item.id]=choice;
   else{
    assert.deepEqual(choice,orders[item.id]);
    save(file,measure(item,doc));
   }
  }
  console.log(item.id,doc.rows.length);
 }
 if(step==='order')save(path,orders);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();
