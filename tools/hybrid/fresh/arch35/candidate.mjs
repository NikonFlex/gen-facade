import assert from 'node:assert/strict';
import {prepare,proposals} from '../arch34/selection.mjs';
import {inspect} from '../corpus33/candidate.mjs';
import {makePlan,checkPlan} from './plan.mjs';
import {roofInput} from './roof.mjs';
import {chooseFacade} from './facade.mjs';
import {styleEvidence} from './series.mjs';

export const config={budget:36,target:2};
export function build(lib,slot,i,{prepareBase=prepare,layout=makePlan,projectWindows}={}){
 const {style,id,alternate}=slot,seed=slot.seed+i;
 const raw=proposals(lib,slot,{seed,budget:1})[0];
 const base=prepareBase(raw,slot,i);
 const plan=layout(base.input,seed,alternate);
 const input=roofInput(base.input,style,seed);
 const facade=chooseFacade(lib,input,plan,projectWindows);
 const project=JSON.parse(JSON.stringify({...base,input:facade.input}));
 const {row,observed}=inspect(lib,project,style,id),h=observed.geometry;
 assert.equal(h.c.plan,slot.plan);
 assert.equal(h.c.floors,slot.floors);
 assert.deepEqual(h.c.rooms,plan.zones);
 checkPlan(plan,h);
 if(h.decor.parts.some(r=>r.cut))throw Error('Несогласованный вырез');
 const evidence=styleEvidence(row,observed.plan.items.map(t=>t.id));
 return {row,seed,base,plan,facade:facade.report,evidence};
}
