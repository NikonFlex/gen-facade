import {writeFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {homes} from './volumes.mjs';
import {profile,review} from './d36.mjs';
import {diagnose,observe,series,targets} from './d36_rows.mjs';

let state=78336;
function uniform(){
 state=(Math.imul(state,1664525)+1013904223)>>>0;
 return state/2**32;
}
function perturb(row,delta){
 return row.map(o=>o.map(v=>v+(2*uniform()-1)*delta/1000));
}
function trials(row,key,delta){
 const values=[0,10,25,50,100,2*delta];
 const counts=values.map(()=>({right:0,wrong:0,ambiguous:0,other:0}));
 for(let i=0;i<1000;i++){
  const noisy=perturb(row,delta);
  values.forEach((value,j)=>{
   const {choice}=diagnose(noisy,value);
   const name=choice===key?'right':['ambiguous','other'].includes(choice)?choice:'wrong';
   counts[j][name]++;
  });
 }
 return counts.map((c,i)=>[i===5?'bound':values[i],...Object.values(c)]);
}
const table=['home\tmm\tmethod\terror\ttolerance\tright\twrong\tambiguous\tother'];
const detail=['home\tmm\tmethod\tarea\tlow_high_mm\ttop\tmiddle\tlow\tchoice'];
function run(h,amplitude){
 for(const [key,x] of Object.entries(series(h,amplitude))){
  review(h,x);
  const a=profile(h,x).area,row=observe(x,targets[h.id]),m=diagnose(row);
  assert.equal(a,profile(h,h).area);
  assert.equal(m.choice,key);
  const text=row.map(o=>o.map(y=>Math.round(y*1000)).join('–')).join(' ');
  detail.push([h.id,amplitude,key,a,text,...Object.values(m)].join('\t'));
  for(const delta of [0,5,10,20,25,50,75,100]){
   for(const stats of trials(row,key,delta))table.push([h.id,amplitude,key,delta,...stats].join('\t'));
  }
 }
}
for(const h of homes)for(const amplitude of [20,60,100,140])run(h,amplitude);
writeFileSync('docs/hybrid/d36-rows.tsv',detail.join('\n')+'\n');
writeFileSync('tmp/hybrid/fresh/d36/noise.tsv',table.join('\n')+'\n');
console.log(detail.length-1,'rows',table.length-1,'cells');
