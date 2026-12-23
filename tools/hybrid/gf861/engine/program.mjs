import {isDeepStrictEqual as same} from 'node:util';
import {profiles21, variants21} from '../../fresh/synth/styles21.mjs';
import {RefusalError} from './codes.mjs';

const REQUIRED_FIELDS = ['style', 'decor', 'finish', 'roof', 'composition', 'rhythm', 'ops'];
const ROOF_TYPES = new Set(['flat', 'shed', 'gable', 'hip']);
const ROOF_FORMS = new Set([null, 'half', 'cross', 'compound']);
const BAND_FIELDS = ['wall', 'from', 'to', 'bottom', 'top', 'role', 'material'];
const ALLOWED_INHERIT_OPTIONAL = ['profile', 'theme', 'colors', 'material', 'secondary', 'deck', 'order'];
const DECOR_KEYS = new Set([
 'scale', 'color', 'material', 'wall', 'floor', 'opening', 'hearth', 'items', 'required',
 'forbid', 'families', 'density', 'overrides', 'locks', 'intensity', 'kelvin', 'roofPattern',
]);

const isPlain = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const isDoor = o => o && o.kind !== 'window';
const refuse = (code, msg) => {
 throw new RefusalError(code, msg);
};

export function validateHouse(house) {
 if (!isPlain(house) || typeof house.id !== 'string' || !house.id) {
  refuse('INVALID_HOUSE', 'house.id должен быть непустой строкой');
 }
 if (!isPlain(house.project) || house.project.version !== '2.5' || !isPlain(house.project.input)) {
  refuse('INVALID_HOUSE', 'house.project должен быть snapshot25 с input');
 }
 if (house.project.input.fixed !== null) {
  refuse('INVALID_HOUSE', 'house.project.input.fixed должен быть null');
 }
 if (!isPlain(house.plan) || !Array.isArray(house.plan.zones) || !Array.isArray(house.plan.floors)) {
  refuse('INVALID_HOUSE', 'house.plan должен содержать zones и floors');
 }
 if (!same(house.project.input.rooms, house.plan.zones)) {
  refuse('INVALID_HOUSE', 'house.project.input.rooms должен совпадать с house.plan.zones');
 }
 if (!Array.isArray(house.doors) || !house.doors.every(row => Array.isArray(row) && row.every(isDoor))) {
  refuse('INVALID_HOUSE', 'house.doors должен быть массивом стен с дверями (без окон)');
 }
}

function knownFields(data, names) {
 if (!isPlain(data)) return;
 for (const k of Object.keys(data)) {
  if (!names.includes(k)) refuse('INVALID_PROGRAM', 'Неизвестный параметр ' + k);
 }
}

function validateProgramShape(program) {
 knownFields(program, [...REQUIRED_FIELDS, ...ALLOWED_INHERIT_OPTIONAL, 'bands', 'native']);
 knownFields(program?.style, ['id', 'variant']);
 knownFields(program?.roof, ['type', 'form', 'fold', 'rise', 'ridgeAt']);
 if (!isPlain(program)) refuse('INVALID_PROGRAM', 'program должен быть объектом');
 for (const key of REQUIRED_FIELDS) {
  if (!Object.hasOwn(program, key)) {
   refuse('INVALID_PROGRAM', `Отсутствует обязательное поле program.${key}`);
  }
 }
 if (!Array.isArray(program.ops)) refuse('INVALID_OP', 'program.ops должен быть массивом');
 for (const op of program.ops) {
  knownFields(op, ['op', 'room', 'floor', 'wall', 'ordinal', ...(op?.op === 'shift' ? ['dx'] : [])]);
 }
 if (program.native === true && program.ops.length > 0) {
  refuse('OP_NATIVE_FORBIDDEN', 'В режиме native:true ops должен быть пустым');
 }
 if (program.bands !== undefined) validateBands(program.bands);
}

function validateBands(bands) {
 if (!Array.isArray(bands)) refuse('INVALID_BANDS', 'bands должен быть массивом');
 for (const [i, band] of bands.entries()) {
  if (!isPlain(band)) refuse('INVALID_BANDS', `Полоса ${i + 1} должна быть объектом`);
  const keys = Object.keys(band);
  if (keys.length !== BAND_FIELDS.length || !BAND_FIELDS.every(k => Object.hasOwn(band, k))) {
   refuse('INVALID_BANDS', `Полоса ${i + 1} должна содержать строго поля ${BAND_FIELDS.join(', ')}`);
  }
 }
}

function validateDecorShape(decor) {
 if (decor === null) return null;
 if (!isPlain(decor)) refuse('INVALID_DECOR', 'program.decor должен быть объектом или null');
 for (const k of Object.keys(decor)) {
  if (!DECOR_KEYS.has(k)) refuse('INVALID_DECOR', `Неизвестное поле decor.${k}`);
 }
 for (const k of ['items', 'required', 'forbid']) {
  if (!Object.hasOwn(decor, k)) continue;
  const arr = decor[k];
  if (!Array.isArray(arr) || !arr.every(Number.isInteger) || new Set(arr).size !== arr.length) {
   refuse('INVALID_DECOR', `decor.${k} должен быть массивом уникальных целых кодов`);
  }
 }
 return structuredClone(decor);
}

function resolveStyleDecor(program, baseDecor) {
 const userDecor = validateDecorShape(program.decor);
 if (program.style === null) {
  if (program.native !== true) {
   refuse('STYLE_NULL_NON_NATIVE', 'style=null разрешён только при native:true');
  }
  if (userDecor === null) return structuredClone(baseDecor ?? null);
  return userDecor;
 }
 if (!isPlain(program.style) || !Number.isInteger(program.style.id)) {
  refuse('UNKNOWN_STYLE', 'style должен быть объектом {id, variant}');
 }
 const main = profiles21.find(p => p.id === program.style.id);
 if (!main) refuse('UNKNOWN_STYLE', `Неизвестный style.id: ${program.style.id}`);
 const variantLabel = program.style.variant ?? null;
 let recipe = main;
 if (variantLabel !== null) {
  const found = variants21.find(v => v.id === main.id && v.label === variantLabel);
  if (!found) refuse('UNKNOWN_STYLE_VARIANT', `Неизвестный вариант "${variantLabel}" для стиля ${main.id}`);
  recipe = found;
 }
 // Replace recipe cleanly with variant (never merge main + variant), then append user items.
 const merged = userDecor ? structuredClone(userDecor) : {};
 const userItems = merged.items ?? [];
 merged.items = [...new Set([...recipe.items, ...userItems])];
 return merged;
}

function resolveRoof(roof, input) {
 if (!isPlain(roof) || !ROOF_TYPES.has(roof.type)) {
  refuse('INVALID_ROOF', `Недопустимый roof.type: ${String(roof?.type)}`);
 }
 const form = roof.form === undefined ? null : roof.form;
 if (!ROOF_FORMS.has(form)) {
  refuse('INVALID_ROOF', `Недопустимый roof.form: ${String(form)}`);
 }
 input.roof = roof.type;
 const outsideBar = input.plan !== 'bar'
  || (Array.isArray(input.points) && input.points.length !== 4)
  || Boolean(input.bay) || Boolean(input.recess);
 input.gableForm = roof.type === 'hip' && form === null && outsideBar ? 'compound' : form;
 if (roof.rise !== undefined) input.rise = roof.rise;
 if (roof.ridgeAt !== undefined) input.ridgeAt = roof.ridgeAt;
 if (roof.fold !== undefined) input.fold = roof.fold;
 else if (roof.type !== 'gable') input.fold = 0;
}

export function buildInput(lib, house, program) {
 validateProgramShape(program);
 const input = structuredClone(house.project.input);
 for (const key of ALLOWED_INHERIT_OPTIONAL) {
  if (Object.hasOwn(program, key) && program[key] !== undefined) {
   input[key] = structuredClone(program[key]);
  }
 }
 if (typeof program.finish !== 'string' || !Object.hasOwn(lib.finishes, program.finish)) {
  refuse('INVALID_FINISH', `Неизвестный режим finish: ${String(program.finish)}`);
 }
 input.finish = program.finish;
 input.bands = program.bands === undefined ? structuredClone(input.bands ?? []) : structuredClone(program.bands);
 input.composition = program.composition;
 input.rhythm = program.rhythm;
 resolveRoof(program.roof, input);
 const decor = resolveStyleDecor(program, house.project.input.decor);
 input.decor = decor;
 if (Array.isArray(decor?.required) && Array.isArray(decor?.forbid)) {
  const conflict = decor.required.find(id => decor.forbid.includes(id));
  if (conflict !== undefined) {
   refuse('DECOR_REQUIRED_SKIPPED', `Деталь ${conflict} одновременно обязательна и запрещена`);
  }
 }
 // Disable hidden search loops inside generate() and defer ray/light passes to passport.mjs.
 input.fixed = null;
 input.lightGoal = null;
 input.roofView = null;
 input.daylight = null;
 input.viewStudy = null;
 input.sunStudy = null;
 if (input.gableForm !== null) input.ridgeLock = null;
 return input;
}
