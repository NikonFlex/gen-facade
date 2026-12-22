import assert from 'node:assert/strict';
import {score} from '../gf82/choice.mjs';

export const jobs=['roof','color','garden'];
export const order=[[1,2,4,5,3,6],[1,4,2,3,5],[1,2,4,5,3,6]];
const visualOrder=[[4,2,1,6,3,5],[1,5,4,2,3],[1,2,3,6,4,5]];
const fallback=[5,3,5];

export function route(text) {
 if(/япон|киото|свет|освещён/i.test(text))return 2;
 if(/красн|falu|фалу/i.test(text))return 1;
 return 0;
}

export function actual(t,g,base) {
 assert.ok(t.ok);
 return score(jobs[g],{facts:t.facts,signals:t.signals},base.signals).s;
}

export function pick(rows,steps,useA=true) {
 const ids=[0,...steps].filter(i=>rows[i].ok);
 return ids.sort((i,j)=>{
  const x=rows[i],y=rows[j];
  if(Math.abs(x.s-y.s)>1e-6) return y.s-x.s;
  return (useA?y.a-x.a:0)||x.fields-y.fields;
 })[0];
}

// Only chosen actions are read here. Replaying a menu does not expose future scores.
export function play(rows,g,initial,critic) {
 assert.equal(initial.length,2);
 assert.ok(initial.every(i=>order[g].includes(i))&&initial[0]!==initial[1]);
 const steps=[...initial];
 const firstUnused=list=>list.find(i=>!steps.includes(i));
 const second=pick(rows,steps);
 const queue=rows[second].s===0?[fallback[g],...order[g]]:order[g];
 steps.push(firstUnused(queue));
 const third=pick(rows,steps);
 const delta=critic?critic(rows[third])-critic(rows[0]):null;
 if(critic)assert.ok(Number.isFinite(delta));
 const switchOrder=critic&&delta<=0;
 steps.push(firstUnused(switchOrder?visualOrder[g]:order[g]));
 return {g,steps,third,delta,pick:pick(rows,steps)};
}

export function preserve(rows,steps) {
 const kept=steps.filter(i=>rows[i].ok&&rows[i].facts.belt);
 const protectedChoice=pick(rows,kept);
 const best=pick(rows,steps);
 return rows[protectedChoice].s+1e-6>=rows[best].s?protectedChoice:best;
}
