import {install} from './install.mjs';
install();

const ALLOWED_TINTS = new Set([8, 9]);
const PHASES = ['base', 'prior', 'rise', 'vent', 'tint'];
const PREFIX_PHASES = {
 prior: new Set(['base', 'prior']),
 rise: new Set(['base', 'prior', 'rise']),
 vent: new Set(['base', 'prior', 'rise', 'vent']),
 tint: new Set(['base', 'prior', 'rise', 'vent', 'tint']),
};

function fail(msg) {
 throw new Error(msg);
}

function deepEqual(a, b) {
 if (Object.is(a, b)) return true;
 if (typeof a !== typeof b || a === null || b === null) return false;
 if (typeof a !== 'object') return false;
 if (Array.isArray(a) !== Array.isArray(b)) return false;
 if (Array.isArray(a)) {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (!deepEqual(a[i], b[i])) return false;
  return true;
 }
 const ka = Object.keys(a);
 const kb = Object.keys(b);
 if (ka.length !== kb.length) return false;
 for (const k of ka) {
  if (!Object.hasOwn(b, k) || !deepEqual(a[k], b[k])) return false;
 }
 return true;
}

function assertEq(actual, expected, msg) {
 if (!deepEqual(actual, expected)) fail(msg);
}

function bestByPrefix(trials, allowedPhases) {
 const usable = [];
 for (let i = 0; i < trials.length; i++) {
  const t = trials[i];
  if (t && t.ok === true && allowedPhases.has(t.phase)) usable.push(i);
 }
 if (!usable.length) fail('Нет допустимых проб для префикса');
 usable.sort(
  (i, j) =>
   trials[j].s - trials[i].s ||
   trials[j].a - trials[i].a ||
   (trials[i].fields?.length ?? 0) - (trials[j].fields?.length ?? 0) ||
   i - j,
 );
 return usable[0];
}

export function rankPrefixes(trials) {
 return {
  prior: bestByPrefix(trials, PREFIX_PHASES.prior),
  rise: bestByPrefix(trials, PREFIX_PHASES.rise),
  vent: bestByPrefix(trials, PREFIX_PHASES.vent),
  tint: bestByPrefix(trials, PREFIX_PHASES.tint),
 };
}

function checkAllowedFlags(id, idx, trial, project, ctx, priorProject) {
 const hasVent = Object.hasOwn(project.input, 'gf84Vent') && project.input.gf84Vent !== undefined;
 const hasTint = Object.hasOwn(project.input, 'gf84Tint') && project.input.gf84Tint !== undefined;
 if (hasVent) {
  if (project.input.gf84Vent !== true) {
   fail(`${id}[${idx}]: недопустимое значение gf84Vent=${String(project.input.gf84Vent)}`);
  }
  if (trial.phase !== 'vent' && trial.phase !== 'tint') {
   fail(`${id}[${idx}]: gf84Vent разрешён только в фазах vent/tint`);
  }
  if (ctx.project.input.roof !== 'flat') {
   fail(`${id}[${idx}]: gf84Vent разрешён только для плоской исходной крыши`);
  }
 }
 if (hasTint) {
  if (!ALLOWED_TINTS.has(project.input.gf84Tint)) {
   fail(`${id}[${idx}]: недопустимое значение gf84Tint=${String(project.input.gf84Tint)}`);
  }
  if (trial.phase !== 'tint') {
   fail(`${id}[${idx}]: gf84Tint разрешён только в фазе tint`);
  }
 }
 // Verify colors change only if it matches gf83 prior accent
 const baseColors = ctx.project.input.colors;
 const nextColors = project.input.colors;
 if (!deepEqual(baseColors, nextColors)) {
  const priorColors = priorProject?.input?.colors;
  const accentOnlyFromBase =
   priorColors &&
   deepEqual({...baseColors, accent: priorColors.accent}, priorColors) &&
   deepEqual(nextColors, priorColors);
  if (!accentOnlyFromBase) {
   fail(`${id}[${idx}]: изменение input.colors.accent не соответствует prior из gf83`);
  }
 }
}

function cloneWithoutTint(project) {
 const copy = structuredClone(project);
 delete copy.input.gf84Tint;
 return copy;
}

export function auditHouseDoc(ctx, doc, priorDoc, deps) {
 const id = doc?.id;
 if (!id || typeof id !== 'string') fail('Некорректный id документа');
 const origRec = structuredClone(ctx.baseCtx.rec);

 assertEq(doc.project, ctx.project, `${id}: несовпадение project с базой`);
 if (!Array.isArray(doc.trials) || doc.trials.length < 2) {
  fail(`${id}: ожидаются минимум trials[0]=base и trials[1]=prior`);
 }
 if (doc.trials[0].phase !== 'base') fail(`${id}: trials[0].phase должен быть base`);
 if (doc.trials[1].phase !== 'prior') fail(`${id}: trials[1].phase должен быть prior`);
 for (let i = 0; i < doc.trials.length; i++) {
  if (!PHASES.includes(doc.trials[i].phase)) {
   fail(`${id}[${i}]: неизвестная фаза ${String(doc.trials[i].phase)}`);
  }
 }

 const priorWinner = priorDoc?.trials?.[priorDoc?.picks?.color];
 if (!priorWinner || priorWinner.ok !== true) {
  fail(`${id}: нет допустимого победителя prior в gf83/local`);
 }
 if (doc.trials[1].hash !== priorWinner.hash) {
  fail(`${id}: hash prior не совпадает с gf83/local`);
 }
 const priorProject = deps.applyPatch(ctx.project, priorWinner.patch);

 const expectedPicks = rankPrefixes(doc.trials);
 assertEq(doc.picks, expectedPicks, `${id}: несовпадение picks с ранжированием по префиксам`);

 const unique = [...new Set([doc.picks.prior, doc.picks.rise, doc.picks.vent, doc.picks.tint])];
 for (const idx of unique) {
  const trial = doc.trials[idx];
  if (!trial || trial.ok !== true) fail(`${id}[${idx}]: победитель не ok`);

  const project = deps.applyPatch(ctx.project, trial.patch);
  const recomputedPatch = deps.computePatch(ctx.project, project);
  assertEq(deps.applyPatch(ctx.project, recomputedPatch), project, `${id}[${idx}]: patch mismatch`);

  if (trial.phase === 'base') {
   assertEq(project, ctx.project, `${id}[${idx}]: base отличается от исходного project`);
  }
  if (trial.phase === 'prior') {
   assertEq(project, priorProject, `${id}[${idx}]: prior отличается от gf83/local`);
  }

  checkAllowedFlags(id, idx, trial, project, ctx, priorProject);

  let checkCtx = ctx;
  const usesAccentFromPrior = !deepEqual(project.input.colors, ctx.project.input.colors);
  if (usesAccentFromPrior) {
   const refProj = structuredClone(ctx.project);
   refProj.input.colors = structuredClone(project.input.colors);
   checkCtx = {...checkCtx, project: refProj};
  }

  let ventRes = null;
  let ventFlowRes = null;
  let tintRes = null;

  // Tint check against picks.vent parent
  if (trial.phase === 'tint' && Object.hasOwn(project.input, 'gf84Tint')) {
   const ventTrial = doc.trials[doc.picks.vent];
   if (!ventTrial || ventTrial.ok !== true) fail(`${id}[${idx}]: нет допустимого родителя picks.vent`);
   const tintParent = deps.applyPatch(ctx.project, ventTrial.patch);
   if (!deepEqual(cloneWithoutTint(project), cloneWithoutTint(tintParent))) {
    fail(`${id}[${idx}]: tint изменил поля помимо input.gf84Tint относительно picks.vent`);
   }
   const expectedColor = ctx.lib.themes?.[project.input.gf84Tint]?.colors?.accent;
   if (typeof expectedColor !== 'string' || !expectedColor) {
    fail(`${id}[${idx}]: нет accent для темы ${project.input.gf84Tint}`);
   }
   const beforeH = deps.generate(ctx.lib, structuredClone(tintParent.input));
   const afterH = deps.generate(ctx.lib, structuredClone(project.input));
   tintRes = deps.verifyTint(beforeH, afterH, expectedColor);
   if (!tintRes || tintRes.ok !== true) {
    fail(`${id}[${idx}]: verifyTint не прошёл: ${tintRes?.reason ?? 'неизвестно'}`);
   }
   if (!deepEqual(trial.evidence?.tint, tintRes)) {
    fail(`${id}[${idx}]: несовпадение evidence.tint с повторным расчётом`);
   }
  }

  // Vent check: first gate on check31(h).applied + flow confirmation, only then allow rec.applied without 127
  if (project.input.gf84Vent === true) {
   const baseH = deps.generate(ctx.lib, structuredClone(ctx.project.input));
   const nextH = deps.generate(ctx.lib, structuredClone(project.input));
   ventRes = deps.verifyVents(baseH, nextH);
   if (!ventRes || ventRes.ok !== true) {
    fail(`${id}[${idx}]: verifyVents не прошёл: ${ventRes?.reason ?? 'неизвестно'}`);
   }
   const applied = deps.check31(nextH).applied;
   const gateReason = deps.gate(ctx.baseCtx.rec, ctx.project.input.decor ?? {}, applied);
   if (gateReason) {
    fail(`${id}[${idx}]: gate не прошёл: ${gateReason}`);
   }
   ventFlowRes = deps.flow(nextH);
   if (!ventFlowRes || ventFlowRes.ok !== true) {
    fail(`${id}[${idx}]: flow не прошёл: ${ventFlowRes?.reason ?? 'неизвестно'}`);
   }
   if (!deepEqual(trial.evidence?.vents, ventRes)) {
    fail(`${id}[${idx}]: несовпадение evidence.vents с повторным расчётом`);
   }
   if (!deepEqual(trial.evidence?.flow, ventFlowRes)) {
    fail(`${id}[${idx}]: несовпадение evidence.flow с повторным расчётом`);
   }
   const nextRec = {
    ...ctx.baseCtx.rec,
    applied: (ctx.baseCtx.rec.applied ?? []).filter(code => code !== 127),
   };
   checkCtx = {
    ...checkCtx,
    baseCtx: {
     ...checkCtx.baseCtx,
     rec: nextRec,
    },
   };
  } else if (trial.phase === 'rise') {
   const nextH = deps.generate(ctx.lib, structuredClone(project.input));
   const riseFlowRes = deps.flow(nextH);
   if (!riseFlowRes || riseFlowRes.ok !== true) {
    fail(`${id}[${idx}]: flow для rise не прошёл: ${riseFlowRes?.reason ?? 'неизвестно'}`);
   }
   if (trial.evidence?.flow != null && !deepEqual(trial.evidence.flow, riseFlowRes)) {
    fail(`${id}[${idx}]: несовпадение evidence.flow для rise с повторным расчётом`);
   }
  }

  const raw = deps.check(checkCtx, project);
  if (!raw || raw.ok !== true) fail(`${id}[${idx}]: повтор check не прошёл: ${raw?.reason ?? ''}`);
  if (raw.hash !== trial.hash) fail(`${id}[${idx}]: hash mismatch`);
  assertEq(raw.facts, trial.facts, `${id}[${idx}]: facts mismatch`);
  assertEq(raw.signals, trial.signals, `${id}[${idx}]: signals mismatch`);
  if (project.input.gf84Vent === true) {
   if (trial.exception !== 'vent') {
    fail(`${id}[${idx}]: для gf84Vent ожидается exception='vent', получено '${String(trial.exception)}'`);
   }
   if (trial.evidence?.originalException !== raw.exception) {
    fail(`${id}[${idx}]: originalException mismatch (ожидалось '${String(raw.exception)}', получено '${String(trial.evidence?.originalException)}')`);
   }
  } else if (Object.hasOwn(trial, 'exception') && raw.exception !== trial.exception) {
   fail(`${id}[${idx}]: exception mismatch`);
  }

  const metrics = deps.score('roof', raw, ctx.base.signals);
  if (metrics.s !== trial.s) fail(`${id}[${idx}]: S mismatch`);
  if (metrics.a !== trial.a) fail(`${id}[${idx}]: A mismatch`);
 }

 assertEq(ctx.baseCtx.rec, origRec, `${id}: мутирован исходный ctx.baseCtx.rec`);
 return {id, selected: 4, replayed: unique.length, ok: true};
}

async function runCli() {
 const {readFileSync} = await import('node:fs');
 const {resolve} = await import('node:path');
 const ids = process.argv.slice(2).filter(a => !a.startsWith('--'));
 if (!ids.length) {
  throw new TypeError('Usage: node tools/hybrid/gf84/audit.mjs 471-h01 [471-h02 ...]');
 }
 const {load} = await import('../fresh/world33/cases.mjs');
 const {check31} = await import('../fresh/synth/check31.mjs');
 const {generate} = await import('../fresh/synth/core.mjs');
 const {DEFAULT_SITE} = await import('../gf5/measure.mjs');
 const {applyPatch, computePatch} = await import('../gf8/gallery/patch.mjs');
 const {score} = await import('../gf82/choice.mjs');
 const {context} = await import('../gf82/run.mjs');
 const {check} = await import('../gf83/check.mjs');
 const {flow} = await import('../gf83/flow.mjs');
 const {gate} = await import('./policy.mjs');
 const {verifyTint} = await import('./tint.mjs');
 const {verifyVents} = await import('./vent.mjs');

 const {lib} = load(DEFAULT_SITE);
 const rowsDir = process.env.GF84_ROWS || 'outputs/gf84/rows';
 const priorDir = process.env.GF83_LOCAL || 'outputs/gf83/local';
 const readJson = file => JSON.parse(readFileSync(file, 'utf8'));
 const deps = {
  generate,
  check31,
  gate,
  flow,
  verifyVents,
  verifyTint,
  score,
  check,
  applyPatch,
  computePatch,
 };

 for (const id of ids) {
  const ctx = context(lib, id);
  const doc = readJson(resolve(rowsDir, `${id}.json`));
  const priorDoc = readJson(resolve(priorDir, `${id}.json`));
  const out = auditHouseDoc(ctx, doc, priorDoc, deps);
  process.stdout.write(`${JSON.stringify(out)}\n`);
 }
}

const isMain = process.argv[1] && process.argv[1].endsWith('/audit.mjs');
if (isMain) {
 const {resolve} = await import('node:path');
 const {fileURLToPath} = await import('node:url');
 if (resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch(err => {
   process.stderr.write(`${err?.stack ?? err}\n`);
   process.exit(1);
  });
 }
}
