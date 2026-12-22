import {ACTIONS, applyAction} from '../actions.mjs';

const VALID_TARGETS = new Set(['flat', 'gable', 'hip', 'shed', 'wood']);
const MAX_OPTIONS = 5;
const DEFAULT_RISE = 1.6;

// Only compatible trim/drainage/parapet codes from roof21.mjs/outlets31.mjs (no chimneys 114/115).
const ROOF_DECOR_SETS = {
 flat: [127, 128],
 hip: [109, 111, 116, 117, 118, 119],
 gable: [109, 110, 111, 112, 116, 117, 118, 119],
 shed: [109, 110, 111, 112, 116, 117, 118, 119],
};

function findAction(id) {
 const act = ACTIONS.find(a => a.id === id);
 if (!act) throw new Error(`Действие не найдено в ACTIONS: ${id}`);
 return act;
}

function addCandidate(out, seen, name, project) {
 if (out.length >= MAX_OPTIONS) return;
 const key = JSON.stringify(project);
 if (seen.has(key)) return;
 seen.add(key);
 out.push({name, project});
}

function appendCompatibleDecor(project, target) {
 const codes = ROOF_DECOR_SETS[target];
 if (!codes?.length) return project;
 const next = structuredClone(project);
 const decor = next.input.decor ? structuredClone(next.input.decor) : {};
 const forbid = new Set(Array.isArray(decor.forbid) ? decor.forbid : []);
 const items = Array.isArray(decor.items) ? [...decor.items] : [];
 let changed = false;
 for (const code of codes) {
  if (forbid.has(code) || items.includes(code)) continue;
  items.push(code);
  changed = true;
 }
 if (!changed) return project;
 decor.items = items;
 next.input.decor = decor;
 return next;
}

function applyRoofCompat(
 project,
 target,
 {useCompound = false, clearFold = false, fromFlat = false} = {},
) {
 const next = structuredClone(project);
 const inp = next.input;
 inp.roof = target;
 if (target !== 'gable' && inp.order === 'gable') {
  inp.order = 'entry';
 }
 if (target === 'gable' && inp.gableForm === 'compound') {
  delete inp.gableForm;
 } else if (target === 'hip' && useCompound) {
  inp.gableForm = 'compound';
 } else if (target !== 'hip' && target !== 'gable') {
  delete inp.gableForm;
 }
 if (target !== 'flat' && (fromFlat || !(Number.isFinite(inp.rise) && inp.rise > 0))) {
  inp.rise = DEFAULT_RISE;
 }
 if (clearFold && inp.fold) {
  inp.fold = 0;
 }
 return next;
}

export function options(base, target) {
 if (!base || typeof base !== 'object' || !base.input) {
  throw new Error('Ожидается исходный project с полем input');
 }
 if (!VALID_TARGETS.has(target)) {
  throw new Error(`Неизвестная цель linked options: ${target}`);
 }
 const out = [];
 const seen = new Set();

 if (target === 'wood') {
  const direct = applyAction(base, findAction('secondary_wood'));
  addCandidate(out, seen, 'direct', direct);
  const withEntry = applyAction(direct, findAction('finish_entry'));
  addCandidate(out, seen, 'wood_entry', withEntry);
  return out;
 }

 const direct = applyAction(base, findAction(`roof_${target}`));
 addCandidate(out, seen, 'direct', direct);

 const fromFlat = base.input.roof === 'flat';
 const isComplex =
  (Array.isArray(base.input.points) && base.input.points.length > 4) ||
  Boolean(base.input.plan && base.input.plan !== 'bar');
 // Minimal geometry adjustment first (clear stale compound/order, ensure positive rise).
 const compat = applyRoofCompat(direct, target, {useCompound: false, clearFold: false, fromFlat});
 addCandidate(out, seen, 'compat', compat);

 if (target === 'hip' && isComplex) {
  const withCompound = applyRoofCompat(direct, target, {useCompound: true, clearFold: false, fromFlat});
  addCandidate(out, seen, 'compound', withCompound);
  const withCompoundNoFold = applyRoofCompat(direct, target, {useCompound: true, clearFold: true, fromFlat});
  addCandidate(out, seen, 'compound_no_fold', withCompoundNoFold);
 } else if (direct.input.fold) {
  const noFold = applyRoofCompat(direct, target, {useCompound: false, clearFold: true, fromFlat});
  addCandidate(out, seen, 'no_fold', noFold);
 }

 // Decor variant based on the cleanest roof geometry candidate (preferring fold=0 when present).
 const baseForDecor =
  out.find(v => v.name === 'compound_no_fold')?.project ??
  out.find(v => v.name === 'no_fold')?.project ??
  out.find(v => v.name === 'compound')?.project ??
  compat;
 addCandidate(out, seen, 'compat_decor', appendCompatibleDecor(baseForDecor, target));

 return out.slice(0, MAX_OPTIONS);
}
