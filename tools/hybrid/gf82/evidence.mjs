import assert from 'node:assert/strict';
import {generate,roofAt} from '../fresh/synth/core.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {catalog21} from '../fresh/synth/registry21.mjs';
import {outlets} from '../fresh/synth/outlets31.mjs';
import {inspectDrain} from '../gf8/linked/drain.mjs';
import {withBelt} from './inspect.mjs';
import {search} from './run.mjs';

const labels=new Map(catalog21.map(([id,,,label])=>[id,label]));
export function explainRoof(reason,before,after,drain) {
 const result={};
 const reasons=reason.split('; ');
 if (reasons.includes('applied')) {
  const lost=before.applied.filter(code=>!after.applied.includes(code));
  assert.ok(lost.length);
  result.applied='Исчезли детали — '+lost.map(n=>n+' '+labels.get(n)).join(', ')+'.';
 }
 const edges=drain.covered?'На всех найденных нижних кромках есть выпуски.':
  drain.missingWalls.length?'Нет выпусков на стенах '+drain.missingWalls.join(', ')+'.':'Нижние кромки не определены.';
 if (reasons.includes('outlets')) {
  assert.ok(after.outlets<before.outlets);
  result.outlets='Число выпусков уменьшилось с исходного уровня ('+before.outlets+' → '+after.outlets+'). '+edges;
 }
 if (reasons.includes('drain-uncovered')) {
  assert.equal(drain.covered,false);
  result['drain-uncovered']=edges;
 }
 return result;
}

// Replay the same proposals to recover rejected inputs. Never turn a refusal into an allowed variant.
export function roofEvidence(lib,house) {
 const job=house.jobs.find(j=>j.id==='roof');
 const base=job.trials[0];
 const ctx={lib,project:house.project,base};
 const evidence=[];
 const repeated=search(ctx,job.id,{withBelt,measure(_ctx,p) {
  const t=job.trials[evidence.length];
  let info={};
  if (!t.ok && /applied|outlets|drain-uncovered/.test(t.reason)) {
   const h=generate(lib,structuredClone(p.input));
   const drain=inspectDrain(h,{outletsFn:outlets,roofAtFn:roofAt});
   info=explainRoof(t.reason,base.signals,check31(h),drain);
  }
  evidence.push(info);
  return t;
 }});
 assert.deepEqual(repeated.trials,job.trials);
 return evidence;
}
