import assert from 'node:assert/strict';
const eps=1e-6;
export function better(start,t) {
 if(!t.ok||!t.facts.belt||start.points.some((v,i)=>!(t.points[i]>=v-eps)))return false;
 assert.equal(t.rules.length,start.rules.length);
 if(start.rules.some(({pass},i)=>pass!==t.rules[i].pass&&t.rules[i].pass!==true))return false;
 return t.s>start.s+eps||(Math.abs(t.s-start.s)<=eps&&t.a>start.a+eps);
}

export function menuBest(start,trials) {
 return trials.filter(t=>better(start,t)).sort((a,b)=>b.s-a.s||b.a-a.a||a.fields-b.fields)[0]??start;
}
