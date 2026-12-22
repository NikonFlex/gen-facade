import test from 'node:test';
import assert from 'node:assert/strict';
import {menu} from '../tools/hybrid/gf822/menu.mjs';
import {choose,protectedParts,widthGain} from '../tools/hybrid/gf822/run.mjs';

test('independent edits can conflict, a refusal rolls back, search retains a compatible alternative',()=>{
 const rows=menu().map(option=>{
  const {cm,theme,code,fold}=option;
  const width=cm*10,finish=theme?100:0,shutters=code?100:0;
  if(cm&&code&&!fold)return {ok:false,option,reason:'Створки пересекаются'};
  return {ok:true,option,width,finish,shutters,s:(width+finish+shutters)/3,a:90,
   edits:Number(cm>0)+Number(code>0)+Number(!!theme)+Number(fold)};
 });
 const {picks,attempts}=choose(rows);
 assert.equal(picks.first,picks.base);
 assert.equal(picks.solo,picks.base);
 assert.equal(attempts.first,0);
 assert.equal(attempts.solo,0);
 assert.equal(rows[picks.best].s,100);
 assert(rows[picks.best].option.fold);
});
test('existing placements survive recoloring and keep their multiplicity',()=>{
 const a={wall:0,id:8,opening:2,color:'red'};
 const home=(...parts)=>({decor:{parts,rooftop:[]},metrics:{finishes:{zones:[]}}});
 assert.equal(protectedParts(home(a),home({...a,color:'blue'})),'');
 assert(protectedParts(home(a,a),home(a)));
 assert(protectedParts(home(a),home({...a,wall:1})));
});
test('all living windows must gain, no credit for another room',()=>{
 const before={walls:[{openings:[{width:1},{width:1},{width:1}]}]};
 const after={walls:[{openings:[{width:1.10},{width:1.05},{width:1.20}]}]};
 assert.equal(widthGain(before,after,[[0,0],[0,1]]),50);
 assert.equal(widthGain(before,after,[[0,0]]),100);
});
