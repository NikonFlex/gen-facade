import {schedule,dimensions,classify} from './shape.mjs';
import {writeFileSync} from 'node:fs';
import assert from 'node:assert/strict';

const [dest,start,rotation]=process.argv.slice(2);
function series(seed){
 return schedule(seed,Number(rotation),process.env.GF37_FINAL==='1').map(slot=>{
  const {width,depth,points}=dimensions(slot.outline,slot.seed,slot.small);
  const pts=points.map(([x,y])=>[x*width,y*depth]);
  assert.equal(classify(pts),slot.outline);
  return {id:slot.id,outline:slot.outline,pts};
 });
}
const paired=[Number(start),Number(start)+10000].map(series);
writeFileSync(dest+'/controls.json',JSON.stringify(paired),{flag:'wx'});
