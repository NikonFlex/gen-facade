import {check31 as defaultCheck31} from '../fresh/synth/check31.mjs';
import {generate as defaultGenerate, roofAt as defaultRoofAt} from '../fresh/synth/core.mjs';
import {outlets as defaultOutlets} from '../fresh/synth/outlets31.mjs';
import {inspectDrain as defaultInspectDrain} from '../gf8/linked/drain.mjs';
import {measure as defaultMeasure} from '../gf82/inspect.mjs';
import {flow as defaultFlow} from './flow.mjs';

const ALLOWED_EXCEPTION_REASONS = new Set(['outlets', 'applied']);
const GABLE_TRIM_CODES = new Set([110, 112]);
const REQUIRED_HIP_EAVES = [109, 111];
const EPS = 1e-6;

function wrap(res, strictReason, exception, evidence) {
 return {...res, strictReason, exception, evidence};
}

function parseTokens(reason) {
 if (typeof reason !== 'string') return [];
 return reason
  .split(';')
  .map(s => s.trim())
  .filter(Boolean);
}

function hasHorizontalWalls(h) {
 if (!Array.isArray(h?.walls) || h.walls.length === 0) return false;
 return h.walls.every(
  w =>
   Array.isArray(w?.top) &&
   w.top.length >= 2 &&
   w.top.every(([, z]) => Number.isFinite(z) && Math.abs(z - w.top[0][1]) <= EPS),
 );
}

function validateTrimException(ctx, h, check31Fn) {
 const nextApplied = check31Fn(h).applied;
 const baseApplied = ctx.baseCtx?.rec?.applied ?? [];
 const lost = baseApplied.filter(id => !nextApplied.includes(id));
 const lostTag = lost.length ? ` (потеряны: [${lost.join(', ')}])` : '';
 if (ctx.project.input.roof !== 'gable' || h.c.roof !== 'hip') {
  return {
   ok: false,
   lost,
   note: `Исключение для applied допустимо только при переходе gable → hip${lostTag}`,
  };
 }
 if (!hasHorizontalWalls(h)) {
  return {
   ok: false,
   lost,
   note: `У вальмовой крыши не подтверждена горизонтальность верхних кромок стен (возможен фронтон)${lostTag}`,
  };
 }
 if (!lost.length || lost.some(id => !GABLE_TRIM_CODES.has(id))) {
  return {
   ok: false,
   lost,
   note: `Потеряны не только фронтонные детали 110/112: [${lost.join(', ')}]`,
  };
 }
 const required = new Set(ctx.project.input.decor?.required ?? []);
 if (lost.some(id => required.has(id))) {
  return {ok: false, lost, note: 'Потеряна обязательная деталь из decor.required'};
 }
 const profileCodes = new Set(ctx.baseCtx?.rec?.codes ?? []);
 if (lost.some(id => profileCodes.has(id))) {
  return {ok: false, lost, note: 'Потеряна деталь стилевого профиля'};
 }
 for (const code of REQUIRED_HIP_EAVES) {
  if (!nextApplied.includes(code)) {
   return {ok: false, lost, note: `Не материализован обязательный элемент ${code}`};
  }
 }
 return {ok: true, lost, note: ''};
}

function cloneContextWithRelaxedRec(ctx, {wantFlow, flowOutlets, wantTrim, lost}) {
 const origRec = ctx.baseCtx.rec;
 const nextRec = {...origRec};
 if (wantFlow) {
  nextRec.outlets = Math.min(Number(origRec.outlets), Number(flowOutlets));
 }
 if (wantTrim) {
  const lostSet = new Set(lost);
  nextRec.applied = origRec.applied.filter(id => !lostSet.has(id));
 }
 return {...ctx, baseCtx: {...ctx.baseCtx, rec: nextRec}};
}

export function check(ctx, project, deps = {}) {
 const measureFn = deps.measure ?? defaultMeasure;
 const generateFn = deps.generate ?? defaultGenerate;
 const check31Fn = deps.check31 ?? defaultCheck31;
 const outletsFn = deps.outlets ?? defaultOutlets;
 const roofAtFn = deps.roofAt ?? defaultRoofAt;
 const inspectDrainFn = deps.inspectDrain ?? defaultInspectDrain;
 const flowFn = deps.flow ?? defaultFlow;

 const baseRes = measureFn(ctx, project, 'roof');
 if (baseRes.ok) {
  return wrap(baseRes, '', 'none', {flow: null, lost: [], note: ''});
 }
 const strictReason = String(baseRes.reason ?? '');
 const tokens = parseTokens(strictReason);
 if (!tokens.length || tokens.some(t => !ALLOWED_EXCEPTION_REASONS.has(t))) {
  return wrap(baseRes, strictReason, 'none', {
   flow: null,
   lost: [],
   note: 'Отказ вне перечня экспериментальных исключений GF8.3',
  });
 }

 const wantFlow = tokens.includes('outlets');
 const wantTrim = tokens.includes('applied');
 const h = generateFn(ctx.lib, structuredClone(project.input));
 if (h.c.roof === ctx.project.input.roof) {
  return wrap(baseRes, strictReason, 'none', {
   flow: null,
   lost: [],
   note: 'Исключения GF8.3 применимы только при реальной смене типа крыши',
  });
 }

 let lost = [];
 let flowRes = null;
 if (wantTrim) {
  const trimCheck = validateTrimException(ctx, h, check31Fn);
  lost = trimCheck.lost;
  if (!trimCheck.ok) {
   return wrap(baseRes, strictReason, 'none', {flow: null, lost, note: trimCheck.note});
  }
 }
 if (wantFlow) {
  if (typeof flowFn !== 'function') {
   return wrap(baseRes, strictReason, 'none', {
    flow: null,
    lost,
    note: 'Недоступна проверка водотока flow(h)',
   });
  }
  flowRes = flowFn(h);
  if (!flowRes || !flowRes.ok) {
   return wrap(baseRes, strictReason, 'none', {
    flow: flowRes ?? null,
    lost,
    note: flowRes?.reason || 'Проверка водотока flow(h) не пройдена',
   });
  }
  if (!Number.isInteger(flowRes.outlets) || flowRes.outlets <= 0) {
   return wrap(baseRes, strictReason, 'none', {
    flow: flowRes,
    lost,
    note: `Некорректное число выпусков flow: ${String(flowRes.outlets)}`,
   });
  }
  const drain = inspectDrainFn(h, {outletsFn, roofAtFn});
  if (!drain.covered) {
   return wrap(baseRes, strictReason, 'none', {
    flow: flowRes,
    lost,
    note: 'Не все нижние кромки покрыты выпусками',
   });
  }
  if (Array.isArray(drain.outlets) && drain.outlets.length !== flowRes.outlets) {
   return wrap(baseRes, strictReason, 'none', {
    flow: flowRes,
    lost,
    note: `Число выпусков flow (${flowRes.outlets}) не совпало с drain (${drain.outlets.length})`,
   });
  }
 }

 const relaxedCtx = cloneContextWithRelaxedRec(ctx, {
  wantFlow,
  flowOutlets: flowRes?.outlets,
  wantTrim,
  lost,
 });
 const rerun = measureFn(relaxedCtx, project, 'roof');
 if (!rerun.ok) {
  return wrap(baseRes, strictReason, 'none', {
   flow: flowRes,
   lost,
   note: `Повторная проверка после исключения не прошла: ${rerun.reason}`,
  });
 }
 if (wantFlow && rerun.signals?.outlets !== flowRes.outlets) {
  return wrap(baseRes, strictReason, 'none', {
   flow: flowRes,
   lost,
   note: `Число выпусков после повтора (${rerun.signals?.outlets}) не совпало с flow (${flowRes.outlets})`,
  });
 }
 const exception = wantFlow && wantTrim ? 'both' : wantFlow ? 'flow' : 'trim';
 return wrap(rerun, strictReason, exception, {
  flow: flowRes,
  lost,
  note: 'Экспериментальный допуск по протоколу GF8.3',
 });
}
