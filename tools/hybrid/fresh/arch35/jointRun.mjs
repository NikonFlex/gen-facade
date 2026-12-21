import {readFileSync,writeFileSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {improve} from './improve.mjs';

const [studio,source,dest,part='0/1']=process.argv.slice(2);
const {lib}=load(studio);
const read=name=>JSON.parse(readFileSync(source+'/'+name+'.json'));
const [i,n]=part.split('/').map(Number);
const cards=read('projects').sort((a,b)=>Number(b.changed)-Number(a.changed));
for(const [j,card] of cards.entries()){
 if(j%n!==i)continue;
 const take=k=>read('houses/'+card.id+'/'+k);
 const result=improve(lib,card,take('project'),take('plan'),take('audit').facade);
 writeFileSync(dest+'/'+card.id+'.json',JSON.stringify(result),{flag:'wx'});
 const {tries,pick,styleChange}=result.audit;
 console.log(card.id,tries.length,pick,styleChange);
}
