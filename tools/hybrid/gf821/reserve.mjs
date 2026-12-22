// GF8.19 used this series to test finish selection. Hold it out of both visual models.
// No static dependencies on the simulator before run.mjs installs the isolated hooks.
import assert from 'node:assert/strict';
import {run} from './run.mjs';
const {panel}=await import('../gf819/scan.mjs');
const {persist}=await import('./frames.mjs');
const [part='0',total='1']=process.argv.slice(2);
for(const [i,item] of panel('test').entries()){
 if(i%+total!==+part)continue;
 const doc=run(item);
 for(const job of doc.jobs)for(const t of job.trials)
  assert(!t.result.reason.includes('Неизвестный параметр'));
 persist('extra',doc);
}
