import {holdout,reference} from './control-plans.mjs';
import assert from 'node:assert/strict';
import {geometryOnly} from './core.mjs';
import {difference,shortlist} from './shortlist.mjs';
import lib from './library.json' with {type:'json'};

const adaptArea=process.argv.includes('--adapt-area');
const families=process.argv.includes('--holdout')?holdout:reference;
function spread(rows){
 if(rows.length<2)return '-';
 return Math.min(...rows.flatMap((p,i)=>rows.slice(0,i).map(q=>difference(p.rows,q.rows)))).toFixed(6);
}
console.log('family floors roof seed goal invalid outside eligible shown firstLoss bestLoss firstSpread spread fixed'.split(' ').join('\t'));
for(const [family,points] of Object.entries(families))for(const floors of [1,2])for(const roof of ['flat','gable'])
 for(const seed of [101,201,301])for(const glass of [.1,.16,.25]){
  const c={plan:'bar',points,width:16,depth:10,deck:'none',floors,roof,seed};
  const {pool,selected}=shortlist(lib,c,geometryOnly,{glass,varyProfile:true,adaptArea});
  assert.equal(pool.length,adaptArea?24:12);
  const valid=pool.filter(p=>!p.rejection),invalid=pool.filter(p=>p.glass===undefined).length;
  assert.equal(!!selected.length,!!valid.length);
  if(valid.length)assert.equal(selected[0].loss,Math.min(...valid.map(p=>p.loss)));
  if(selected.length>1)assert.ok(+spread(selected)>=.15);
  for(const p of selected){
   assert.ok(p.loss<=.02+1e-10);
   const frozen=shortlist(lib,{...c,seed:p.seed,profile:p.profile,target:p.target,fixed:p.rows},geometryOnly,{glass,varyProfile:true,adaptArea});
   assert.equal(frozen.selected.length,1);
   assert.deepEqual(frozen.selected[0].rows,p.rows);
  }
  console.log([family,floors,roof,seed,glass,invalid,pool.length-invalid-valid.length,valid.length,selected.length,
   valid[0]?.loss.toFixed(6)??'-',selected[0]?.loss.toFixed(6)??'-',spread(valid.slice(0,3)),spread(selected),selected.length].join('\t'));
 }
