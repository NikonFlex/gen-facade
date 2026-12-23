import {isDeepStrictEqual} from 'node:util';
import {measureFacade} from '../fresh/arch35/facade.mjs';
import {roofAt} from '../fresh/synth/core.mjs';
import {outlets} from '../fresh/synth/outlets31.mjs';
import {inspectDrain} from '../gf8/linked/drain.mjs';
import {diagnostics} from '../gf85/quality.mjs';
import {grade} from '../gf819/scan.mjs';

const EPS = 1e-6;
const equal = (x, y) => Math.abs(x - y) <= EPS;
const matchingBelt = (z, b) =>
 z.wall === b.wall &&
 z.material === b.material &&
 z.role === b.role &&
 ['from', 'to', 'bottom', 'top'].every(k => equal(z[k], b[k]));

function firstSix(before, h, checks) {
 const {zones} = h.metrics.finishes;
 const belt =
  before.c.finish !== 'base' ||
  before.metrics.finishes.zones.every(b => zones.some(z => matchingBelt(z, b)));
 const accent =
  h.c.finish === 'entry' &&
  zones.find(
   z =>
    z.role === 'accent' &&
    h.walls[z.wall].openings.some(o => o.kind === 'entry' && o.u >= z.from && o.u <= z.to),
  );
 const contrast = !accent || accent.main.delta >= 0.1 - EPS;
 const {covered} = inspectDrain(h, {outletsFn: outlets, roofAtFn: roofAt});
 return [...checks.map(n => n === 0), covered, belt, contrast].map(pass => ({pass}));
}

export function quality(state, prior, h, signals) {
 const {before, base} = state;
 const m = measureFacade(h);
 const checks = [m.corner, m.pier, m.aspect].map(([ok, count]) => count - ok);
 const q = diagnostics(firstSix(before, h, checks), h);
 const flags = q.rules.map(r => r.pass);
 const mismatch = isDeepStrictEqual(checks, signals.checks)
  ? ''
  : 'Расхождение проверок проёмов с движком';
 const aDrop = q.a < prior.a - EPS ? 'Снизилась оценка A относительно GF8.22' : '';
 const reason = [mismatch, grade(base.flags, flags), grade(prior.flags, flags), aDrop]
  .filter(Boolean)
  .join('. ');
 return {ok: !reason, reason, a: q.a, flags};
}
