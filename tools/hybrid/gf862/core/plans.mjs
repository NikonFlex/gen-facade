// Plan-only source. No generate(), catalogue(), illumination, window or facade pass.
import {pathToFileURL} from 'node:url';
import {makeHouse,slots} from '../../gf861/panel.mjs';

export function empty(i,seed){
 const slot={...slots[i%12],seed,block:(i+Math.floor(i/12))%4};
 const {plan,doors,project}=makeHouse(slot,0);
 return {id:'g'+seed,seed,cell:i%12,form:slot.outline,ring:plan.pts,
  floors:plan.floors.length,zones:plan.zones,doors,neighbours:project.input.neighbours};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 for(const [start,count] of [[9620000,144],[8620000,1500]]){
  for(let i=0;i<count;i++){
   try{console.log(JSON.stringify(empty(i,start+i)))}
   catch(e){console.log(JSON.stringify({seed:start+i,reason:e.message}))}
  }
 }
}
