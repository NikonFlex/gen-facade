import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {geometryOnly} from './core.mjs';
import {orderLoss} from './composition.mjs';

const lib=JSON.parse(readFileSync(new URL('./library.json',import.meta.url)));
console.log('plan\torder\tn\tchanged\timproved\tbefore\tafter');
for(const plan of Object.keys(lib.plans))for(const order of ['entry','wall','gable']){
 let n=0,changed=0,improved=0,before=0,after=0;
 for(const entryAt of [.3,.5])for(const ridgeAt of [.5,.65])for(const floors of [1,2]){
  for(let seed=0;seed<8;seed++){
   const input={plan,entryAt,ridgeAt,floors,seed,deck:floors===1?'none':'both'};
   const base=geometryOnly(lib,input),next=geometryOnly(lib,{...input,order});
   const a=orderLoss({...base,c:next.c}),b=orderLoss(next);
   assert.ok(b<=a+1e-8);
   changed+=Number(base.choice.selected!==next.choice.selected);
   improved+=Number(b<a-1e-8);
   before+=a;after+=b;n++;
  }
 }
 console.log([plan,order,n,changed,improved,(before/n).toFixed(4),(after/n).toFixed(4)].join('\t'));
}
